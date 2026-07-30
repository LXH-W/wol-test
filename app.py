from flask import Flask, render_template, jsonify, request
import wol_core
from wol_core import run_test, get_device_status, device_status
import threading
import time

app = Flask(__name__)

# 测试任务状态
test_running = False
current_config = {}

@app.route('/')
def index():
    """首页"""
    return render_template('index.html')

@app.route('/api/status')
def api_status():
    """获取设备状态API"""
    devices = get_device_status()
    return jsonify({
        'devices': devices,
        'total': len(devices),
        'running': test_running,
        'phase': wol_core.test_phase
    })

@app.route('/api/start', methods=['POST'])
def api_start():
    """启动测试"""
    global test_running, current_config
    
    if test_running:
        return jsonify({'status': 'error', 'message': '测试正在运行中'})
    
    data = request.json
    current_config = {
        'start_ip': data.get('start_ip'),
        'end_ip': data.get('end_ip'),
        'username': data.get('username'),
        'password': data.get('password'),
        'interface_name': data.get('interface_name'),
        'total_test_count': data.get('total_test_count', 1),
        'system_type': data.get('system_type')
    }
    
    # 清空旧状态
    device_status.clear()
    wol_core.stop_event.clear()  # 重置停止事件
    
    # 启动测试线程
    test_running = True
    wol_core.test_phase = 'scanning'
    thread = threading.Thread(
        target=run_test,
        args=(
            current_config['start_ip'],
            current_config['end_ip'],
            current_config['username'],
            current_config['password'],
            current_config['interface_name'],
            current_config['total_test_count'],
            current_config['system_type']
        ),
        daemon=True
    )
    thread.start()
    
    # 监控测试是否完成（run_test 结束 = 所有设备线程完成）
    def monitor_test():
        global test_running
        thread.join()  # 等待 run_test 结束（run_test 内部已等待所有设备线程）
        test_running = False
        
        # 检查是否是主动停止
        if wol_core.stop_event.is_set():
            # 主动停止：清空数据
            wol_core.test_phase = 'idle'
            device_status.clear()
    
    monitor_thread = threading.Thread(target=monitor_test, daemon=True)
    monitor_thread.start()
    
    return jsonify({'status': 'success', 'message': '测试已启动'})

@app.route('/api/stop', methods=['POST'])
def api_stop():
    """停止测试"""
    global test_running
    
    # 如果测试已完成或空闲，直接清空数据
    if wol_core.test_phase in ('idle', 'completed'):
        wol_core.test_phase = 'idle'
        device_status.clear()
        test_running = False
        return jsonify({'status': 'success', 'message': '已停止测试'})
    
    # 测试进行中，发送停止信号
    wol_core.stop_event.set()
    test_running = False
    # 不清空数据，不改变 test_phase，等所有线程结束后由 monitor_test 处理
    return jsonify({'status': 'success', 'message': '已发送停止信号'})

if __name__ == '__main__':
    app.config['TEMPLATES_AUTO_RELOAD'] = True  # 自动重新加载模板
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # 禁用静态文件缓存
    app.run(host='0.0.0.0', port=5000, debug=True)
