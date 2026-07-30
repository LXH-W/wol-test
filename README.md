# wol-test

> 批量 WOL 自动化测试平台 | 支持 Linux/Windows 远程关机与唤醒 | 实时 Web 监控看板


## 📖 项目简介

基于 **Flask** 的 WOL（Wake-On-LAN）批量自动化测试平台。

- 🔍 自动扫描指定 IP 范围内的在线设备
- 🔄 循环执行：远程关机 → 发送唤醒包 → 验证可用性
- 🖥️ 双平台支持：Linux（SSH）和 Windows（WinRM）
- 📊 实时 Web 看板：设备卡片展示测试进度、成功/失败次数
- ⏹️ 优雅停止：支持手动停止测试，自动清理状态

适用于服务器机房运维、WOL 可靠性压力测试、远程管理批量验证等场景。

UI:
<img width="1405" height="680" alt="image" src="https://github.com/user-attachments/assets/a1d4bb0e-b855-4989-b114-914dfe6e31be" />
<img width="1405" height="850" alt="image" src="https://github.com/user-attachments/assets/09207c7a-ef85-4b58-811a-8cbba68df97c" />


## 🚀 快速开始

### 环境要求

| 依赖 | 版本 |
|------|------|
| Python | 3.8+ |

### 方式一：源码运行（开发模式）

```bash
# 1. 克隆仓库
git clone https://github.com/LKH-W/wol-test.git

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动服务
python app.py
```
启动后访问：`http://127.0.0.1:5000`

### 方式二：打包为独立可执行文件（无 Python 环境也可运行）
```bash
# 1. 克隆仓库
git clone https://github.com/LKH-W/wol-test.git

# 2. 安装依赖
pip install -r requirements.txt

# 3. 安装 PyInstaller
pip install pyinstaller

# 4. 执行打包（使用项目中的 package.spec）
pyinstaller package.spec
```

- 访问请使用 Google Chrome


## 🖥️ 设备要求

### Linux系统设置

```bash
1、支持ping
2、支持远程连接SSH (账号需要sudo权限)
```

### Windows系统设置

```bash
1、支持ping和设置系统账号的密码

2、将"网络配置文件"从"公用网络"改为"专用网络" （开始菜单 → 设置 → 网络和 Internet → 属性）

3、开启winrm，用管理员权限打开windows powershell，并执行以下命令

Ⅰ 快速配置WinRM服务（启动服务、设置防火墙）
winrm quickconfig

Ⅱ 查看当前监听器状态
winrm enumerate winrm/config/listener

如果不存在HTTP监听器, 则创建HTTP监听器（监听所有地址，端口5985）
winrm create winrm/config/Listener?Address=*+Transport=HTTP

Ⅲ 启用基本认证（允许用户名密码登录）
winrm set winrm/config/service/auth '@{Basic="true"}'

Ⅳ 允许未加密通信（HTTP协议必需）
winrm set winrm/config/service '@{AllowUnencrypted="true"}'

4、按 Win + R，然后输入 services.msc 找到 Windows Remote Management (WS-Management) 启动类型修改为自动

5、关闭防火墙
```

