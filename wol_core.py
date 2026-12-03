import paramiko
import winrm
import subprocess
import platform
import time
import logging
import threading
from wakeonlan import send_magic_packet
from datetime import datetime

# 全局状态存储
device_status = {}
status_lock = threading.Lock()
test_phase = 'idle'  # idle, scanning, running, completed
stop_event = threading.Event()  # 停止测试信号

def setup_logger():
    """设置日志配置"""
    logger = logging.getLogger(__name__)
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler = logging.FileHandler('app.log', encoding='utf-8')
    file_handler.setLevel(logging.WARNING)
    file_handler.setFormatter(formatter)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logging.getLogger("paramiko").setLevel(logging.ERROR)
    return logger

def update_device_status(ip, status, mac="", test_count=0, success=0, fail=0, total_count=0, message=""):
    """更新设备状态"""
    with status_lock:
        if ip not in device_status:
            device_status[ip] = {
                "ip": ip,
                "mac": mac,
                "status": "idle",  # idle, testing, success, fail
                "test_count": 0,
                "success": 0,
                "fail": 0,
                "total_count": 0,
                "last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "message": ""
            }
        device_status[ip]["status"] = status
        if mac:
            device_status[ip]["mac"] = mac
        if test_count:
            device_status[ip]["test_count"] = test_count
        if success:
            device_status[ip]["success"] = success
        if fail:
            device_status[ip]["fail"] = fail
        if total_count:
            device_status[ip]["total_count"] = total_count
        device_status[ip]["last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if message:
            device_status[ip]["message"] = message

def scan_online_devices(start_ip, end_ip):
    """扫描指定网络中的所有在线设备"""
    start_parts = start_ip.split('.')
    end_parts = end_ip.split('.')
    online_devices = []
    logger = setup_logger()
    
    for i in range(int(start_parts[3]), int(end_parts[3]) + 1):
        ip = f"{start_parts[0]}.{start_parts[1]}.{start_parts[2]}.{i}"
        if platform.system().lower() == 'windows':
            command = ['ping', '-n', '2', ip]
            encoding = 'gbk'
        else:
            command = ['ping', '-c', '2', '-W', '5', ip]
            encoding = 'utf-8'
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding=encoding
        )
        if "ttl" in result.stdout.lower():
            online_devices.append(ip)
            update_device_status(ip, "idle", message="设备在线，待测试")
        else:
            logger.error(f"无法ping通: {ip}")

        # 检查停止信号
        if stop_event.is_set():
            break

    return online_devices

def test_linux_wake_on_lan(ip, username, password, interface_name, total_test_count):
    """Linux系统网络唤醒测试"""
    logger = setup_logger()
    count = 0
    success_count = 0
    fail_count = 0
    stopped = False  # 停止标志
    
    # 初始化状态，设置总测试次数
    update_device_status(ip, "testing", total_count=int(total_test_count), test_count=0, success=0, fail=0, message="开始测试...")
    
    for count in range(int(total_test_count)):
        count += 1
        update_device_status(ip, "testing", test_count=count, message=f"第{count}次测试进行中...")

        try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            client.connect(ip, 22, username, password)
            command = f"echo '{password}' | sudo -S cat /sys/class/net/{interface_name}/address"
            stdin, stdout, stderr = client.exec_command(command)
            mac_address = stdout.read().decode().strip()
            if not mac_address:
                logger.error(f"{ip}设备获取MAC地址失败")
                fail_count += 1
                update_device_status(ip, "fail", fail=fail_count, message=f"获取MAC地址失败")
                break
            
            update_device_status(ip, "testing", mac=mac_address, message=f"获取MAC地址: {mac_address}")
            
            time.sleep(2)
            client.exec_command(f"echo '{password}' | sudo -S shutdown -h now")
            time.sleep(3)
            client.close()
            logger.info(f"{ip}设备第{count}次关机")
            update_device_status(ip, "testing", message=f"第{count}次关机成功")

        except Exception as e:
            logger.error(f"{ip}第{count}次关机失败: {e}")
            fail_count += 1
            update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次关机失败: {str(e)[:50]}")
            break

        else:
            for attempt in range(1,7):
                # 等待60秒，确保设备关机完成
                for _ in range(12):
                    time.sleep(5)
                    # 检查停止信号
                    if stop_event.is_set():
                        stopped = True
                        break

                if stopped:
                    logger.warning(f"{ip}设备在第{count}次关机后, 被手动停止测试")
                    fail_count += 1
                    update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次关机后, 被手动停止测试")
                    break

                update_device_status(ip, "testing", message="发送唤醒包...")
                for _ in range(2):
                    send_magic_packet(mac_address, port=9)
                    time.sleep(3)

                # 等待60秒，确保设备开机完成
                for _ in range(12):
                    time.sleep(5)
                    # 检查停止信号
                    if stop_event.is_set():
                        stopped = True
                        break

                if stopped:
                    logger.warning(f"{ip}设备在第{count}次唤醒后, 被手动停止测试")
                    fail_count += 1
                    update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次唤醒后, 被手动停止测试")
                    break

                if scan_online_devices(ip, ip):
                    break
                else:
                    logger.error(f"{ip}--{mac_address}唤醒失败--{attempt}，重新尝试唤醒中...")
                    update_device_status(ip, "testing", message=f"唤醒失败--{attempt}，重新尝试唤醒中...")

            if stopped:
                break

            if scan_online_devices(ip, ip):
                logger.info(f"{ip}--{mac_address}设备第{count}次唤醒成功")
                success_count += 1
                update_device_status(ip, "testing", success=success_count, message=f"第{count}次唤醒成功")
                time.sleep(5)
            else:
                logger.error(f"{ip}--{mac_address}设备第{count}次唤醒失败")
                fail_count += 1
                update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次唤醒失败")
                break

    # 所有测试完成，且不是失败状态，设为成功
    if success_count == int(total_test_count) and fail_count == 0:
        logger.warning(f"{ip}设备{total_test_count}次测试全部成功")
        update_device_status(ip, "success", success=success_count, fail=fail_count, message="所有测试完成，全部成功")
    
def test_windows_wake_on_lan(ip, username, password, interface_name, total_test_count):
    """Windows系统网络唤醒测试"""
    logger = setup_logger()
    count = 0
    success_count = 0
    fail_count = 0
    stopped = False  # 停止标志
    
    # 初始化状态，设置总测试次数
    update_device_status(ip, "testing", total_count=int(total_test_count), test_count=0, success=0, fail=0, message="开始测试...")
    
    for count in range(int(total_test_count)):
        count += 1
        update_device_status(ip, "testing", test_count=count, message=f"第{count}次测试进行中...")
        
        try:
            session = winrm.Session(f'http://{ip}:5985/wsman', auth=(username, password))
            result = session.run_ps(f'(Get-NetAdapter -Name "{interface_name}").MacAddress')
            mac_address = result.std_out.decode('gbk').strip()
            if not mac_address:
                logger.error(f"{ip}设备获取MAC地址失败")
                fail_count += 1
                update_device_status(ip, "fail", fail=fail_count, message=f"获取MAC地址失败")
                break
            
            update_device_status(ip, "testing", mac=mac_address, message=f"获取MAC地址: {mac_address}")
            
            time.sleep(2)
            session.run_cmd("shutdown /s /t 0 /f")
            time.sleep(5)
            logger.info(f"{ip}设备第{count}次关机")
            update_device_status(ip, "testing", message=f"第{count}次关机成功")

        except Exception as e:
            logger.error(f"{ip}第{count}次关机失败: {e}")
            fail_count += 1
            update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次关机失败: {str(e)[:50]}")
            break

        else:
            for attempt in range(1,7):
                # 等待60秒，确保设备关机完成
                for _ in range(12):
                    time.sleep(5)
                    # 检查停止信号
                    if stop_event.is_set():
                        stopped = True
                        break

                if stopped:
                    logger.warning(f"{ip}设备在第{count}次关机后, 被手动停止测试")
                    fail_count += 1
                    update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次关机后, 被手动停止测试")
                    break

                update_device_status(ip, "testing", message="发送唤醒包...")
                for _ in range(2):
                    send_magic_packet(mac_address, port=9)
                    time.sleep(3)

                # 等待60秒，确保设备开机完成
                for _ in range(12):
                    time.sleep(5)
                    # 检查停止信号
                    if stop_event.is_set():
                        stopped = True
                        break

                if stopped:
                    logger.warning(f"{ip}设备在第{count}次唤醒后, 被手动停止测试")
                    fail_count += 1
                    update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次唤醒后, 被手动停止测试")
                    break

                if scan_online_devices(ip, ip):
                    break
                else:
                    logger.error(f"{ip}--{mac_address}唤醒失败--{attempt}，重新尝试唤醒中...")
                    update_device_status(ip, "testing", message=f"唤醒失败--{attempt}，重新尝试唤醒中...")

            if stopped:
                break

            if scan_online_devices(ip, ip):
                logger.info(f"{ip}--{mac_address}设备第{count}次唤醒成功")
                success_count += 1
                update_device_status(ip, "testing", success=success_count, message=f"第{count}次唤醒成功")
                time.sleep(5)
            else:
                logger.error(f"{ip}--{mac_address}设备第{count}次唤醒失败")
                fail_count += 1
                update_device_status(ip, "fail", fail=fail_count, message=f"第{count}次唤醒失败")
                break

    # 所有测试完成，且不是失败状态，设为成功
    if success_count == int(total_test_count) and fail_count == 0:
        logger.warning(f"{ip}设备{total_test_count}次测试全部成功")
        update_device_status(ip, "success", success=success_count, fail=fail_count, message="所有测试完成，全部成功")

def run_test(start_ip, end_ip, username, password, interface_name, total_test_count, system_type):
    """执行网络唤醒测试"""
    global test_phase
    logger = setup_logger()
    
    if system_type == "1":  # Linux
        logger.warning(f"网络唤醒测试IP范围: {start_ip} - {end_ip}")
        test_phase = 'scanning'
        online_devices = scan_online_devices(start_ip, end_ip)
        test_phase = 'running'
        
        # 收集所有设备线程
        device_threads = []
        for ip in online_devices:
            thread = threading.Thread(
                name=ip,
                target=test_linux_wake_on_lan,
                args=(ip, username, password, interface_name, total_test_count),
                daemon=True
            )
            thread.start()
            device_threads.append(thread)
            time.sleep(2)
        
        # 等待所有设备线程完成
        logger.info(f"等待 {len(device_threads)} 台设备测试完成...")
        for thread in device_threads:
            thread.join()
        
        logger.info("所有设备测试完成")
        test_phase = 'completed'

    elif system_type == "2":  # Windows
        logger.warning(f"网络唤醒测试IP范围: {start_ip} - {end_ip}")
        test_phase = 'scanning'
        online_devices = scan_online_devices(start_ip, end_ip)
        test_phase = 'running'
        
        # 收集所有设备线程
        device_threads = []
        for ip in online_devices:
            thread = threading.Thread(
                name=ip,
                target=test_windows_wake_on_lan,
                args=(ip, username, password, interface_name, total_test_count),
                daemon=True
            )
            thread.start()
            device_threads.append(thread)
            time.sleep(2)
        
        # 等待所有设备线程完成
        logger.info(f"等待 {len(device_threads)} 台设备测试完成...")
        for thread in device_threads:
            thread.join()
        
        logger.info("所有设备测试完成")
        test_phase = 'completed'
    else:
        logger.info("无效的系统类型选择")
        test_phase = 'idle'
        return

def get_device_status():
    """获取所有设备状态"""
    with status_lock:
        return list(device_status.values())