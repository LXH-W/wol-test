// 全局状态
let currentPage = 1;
const pageSize = 8;
let devices = [];
let autoRefresh = null;
let currentView = 'config'; // 'config' | 'device'

// localStorage key
const STORAGE_KEY = 'wol_test_state';

document.addEventListener('DOMContentLoaded', async function() {
    // 绑定事件
    document.getElementById('startBtn').addEventListener('click', startTest);
    document.getElementById('stopBtn').addEventListener('click', stopTest);
    document.getElementById('refreshBtn').addEventListener('click', refreshData);
    
    // 检查后端状态决定初始页面
    await initPage();
});

async function initPage() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        const phase = data.phase || 'idle';
        
        // 检查是否在停止过程中刷新页面
        // test_running 为 False 但 phase 不是 idle，说明正在等待停止完成
        if (!data.running && (phase === 'running' || phase === 'scanning')) {
            // 先隐藏所有页面内容，避免遮罩下显示其他内容
            document.getElementById('mainHeader').style.display = 'none';
            document.getElementById('configPage').style.display = 'none';
            document.getElementById('devicePage').style.display = 'none';
            document.getElementById('headerInfo').style.display = 'none';
            
            // 显示停止中的遮罩并继续等待
            const loadingEl = document.getElementById('loadingOverlay');
            loadingEl.style.display = 'flex';
            
            // 轮询等待后端处理完
            let waited = 0;
            while (waited < 30) {
                await new Promise(r => setTimeout(r, 1000));
                waited++;
                
                try {
                    const statusRes = await fetch('/api/status');
                    const statusData = await statusRes.json();
                    
                    if (statusData.phase === 'idle') {
                        break;
                    }
                } catch (e) {
                    // 忽略错误
                }
            }
            
            // 隐藏遮罩，显示配置页
            loadingEl.style.display = 'none';
            localStorage.setItem(STORAGE_KEY, 'config');
            currentView = 'config';
            showPage('config');
            return;
        }
        
        // 如果后端正在运行测试或扫描，直接显示设备页面
        if (data.running || phase === 'scanning' || phase === 'running') {
            currentView = 'device';
            showPage('device');
            startAutoRefresh();
        } else if (phase === 'completed') {
            // 测试完成但后端未重启，保持设备页面显示结果
            currentView = 'device';
            showPage('device');
            startAutoRefresh();
        } else {
            // idle - 后端已重启或空闲，清除 localStorage，显示配置页面
            localStorage.removeItem(STORAGE_KEY);
            currentView = 'config';
            showPage('config');
        }
        
        // 初始加载数据
        refreshData();
    } catch (error) {
        console.error('初始化失败:', error);
        // 默认显示配置页
        showPage('config');
    }
}

function showPage(pageName) {
    const configPage = document.getElementById('configPage');
    const devicePage = document.getElementById('devicePage');
    const headerInfo = document.getElementById('headerInfo');
    const mainHeader = document.getElementById('mainHeader');
    
    // 确保 header 显示（使用 flex 保持原布局）
    mainHeader.style.display = 'flex';
    
    if (pageName === 'device') {
        configPage.style.display = 'none';
        devicePage.style.display = 'block';
        headerInfo.style.display = 'flex';
        localStorage.setItem(STORAGE_KEY, 'device');
    } else {
        configPage.style.display = 'block';
        devicePage.style.display = 'none';
        headerInfo.style.display = 'none';
        localStorage.setItem(STORAGE_KEY, 'config');
    }
    currentView = pageName;
}

function startAutoRefresh() {
    if (autoRefresh) {
        clearInterval(autoRefresh);
    }
    autoRefresh = setInterval(refreshData, 3000);
}

function stopAutoRefresh() {
    if (autoRefresh) {
        clearInterval(autoRefresh);
        autoRefresh = null;
    }
}

async function startTest() {
    const config = {
        system_type: document.getElementById('systemType').value,
        start_ip: document.getElementById('startIp').value.trim(),
        end_ip: document.getElementById('endIp').value.trim(),
        username: document.getElementById('username').value.trim(),
        password: document.getElementById('password').value.trim(),
        interface_name: document.getElementById('interfaceName').value.trim(),
        total_test_count: parseInt(document.getElementById('testCount').value) || 1
    };
    
    // 简单验证 - 必填字段
    if (!config.start_ip || !config.end_ip || !config.username || !config.password || !config.interface_name) {
        alert('请填写所有必填字段');
        return;
    }

    // 验证：测试次数必须为正整数
    const testCountRaw = document.getElementById('testCount').value.trim();
    if (!/^[1-9]\d*$/.test(testCountRaw)) {
        alert('测试次数必须为正整数');
        return;
    }

    // 验证：IP 地址格式（x.x.x.x）
    const ipRegex = /^((25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(25[0-5]|2[0-4]\d|[01]?\d\d?)$/;
    if (!ipRegex.test(config.start_ip)) {
        alert('起始IP格式不正确，必须为 x.x.x.x 格式（0-255）');
        return;
    }
    if (!ipRegex.test(config.end_ip)) {
        alert('结束IP格式不正确，必须为 x.x.x.x 格式（0-255）');
        return;
    }
    
    // 验证：结束IP必须大于或等于起始IP（比较最后一段）
    const startLastOctet = parseInt(config.start_ip.split('.')[3]);
    const endLastOctet = parseInt(config.end_ip.split('.')[3]);
    if (endLastOctet < startLastOctet) {
        alert('结束IP的最后一段必须大于或等于起始IP的最后一段');
        return;
    }
    
    try {
        const response = await fetch('/api/start', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(config)
        });
        const data = await response.json();
        
        if (data.status === 'success') {
            // 保存配置到 localStorage
            localStorage.setItem(STORAGE_KEY, 'device');
            
            // 切换到设备页面
            showPage('device');
            startAutoRefresh();
            refreshData();
        } else {
            alert('启动失败: ' + data.message);
        }
    } catch (error) {
        alert('请求失败: ' + error.message);
    }
}

async function stopTest() {
    if (!confirm('确定要停止当前测试，并返回配置页面吗？')) return;
    
    try {
        // 1. 发送停止请求（只发信号，不清空数据）
        const response = await fetch('/api/stop', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'}
        });
        const data = await response.json();
        
        if (data.status === 'success') {
            // 2. 显示停止中的遮罩
            const loadingEl = document.getElementById('loadingOverlay');
            loadingEl.style.display = 'flex';
            
            // 3. 轮询检查后端状态，最多30秒
            let waited = 0;
            while (waited < 30) {
                await new Promise(r => setTimeout(r, 1000));
                waited++;
                
                try {
                    const statusRes = await fetch('/api/status');
                    const statusData = await statusRes.json();
                    
                    // 后端已处理完，phase 变为 idle
                    if (statusData.phase === 'idle') {
                        break;
                    }
                } catch (e) {
                    // 忽略轮询错误，继续等待
                }
            }
            
            // 4. 隐藏遮罩，清空前端数据
            loadingEl.style.display = 'none';
            localStorage.setItem(STORAGE_KEY, 'config');
            stopAutoRefresh();
            devices = [];
            
            // 5. 切换回配置页面
            showPage('config');
            
            // 重置 header 状态
            document.getElementById('totalDevices').textContent = '设备总数: 0';
            document.getElementById('testCountInfo').textContent = '测试次数: 0';
            document.getElementById('runningStatus').innerHTML = '';
            document.getElementById('runningStatus').className = 'status-badge';
            
            // 清空设备网格
            const grid = document.getElementById('deviceGrid');
            grid.innerHTML = '';
        }
    } catch (error) {
        alert('停止失败: ' + error.message);
        // 隐藏遮罩
        const loadingEl = document.getElementById('loadingOverlay');
        if (loadingEl) loadingEl.style.display = 'none';
    }
}

async function refreshData() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        
        devices = data.devices || [];
        
        const testCount = parseInt(document.getElementById('testCount').value) || 1;
        
        // 更新 header 信息
        document.getElementById('totalDevices').textContent = `设备总数: ${data.total || 0}`;
        document.getElementById('testCountInfo').textContent = `测试次数: ${testCount}`;
        
        // 根据 phase 更新状态徽章
        const phase = data.phase || 'idle';
        const statusEl = document.getElementById('runningStatus');
        
        if (phase === 'scanning') {
            statusEl.innerHTML = '<span class="spinner"></span>扫描中';
            statusEl.className = 'status-badge scanning';
        } else if (phase === 'running') {
            statusEl.innerHTML = '▶ 运行中';
            statusEl.className = 'status-badge running';
        } else if (phase === 'completed') {
            statusEl.innerHTML = '✅ 测试完成';
            statusEl.className = 'status-badge completed';
            stopAutoRefresh();
        } else {
            // idle
            if (currentView === 'device') {
                statusEl.innerHTML = '✅ 测试完成';
                statusEl.className = 'status-badge completed';
                stopAutoRefresh();
            }
        }
        
        if (currentView === 'device') {
            renderDevices();
            renderPagination();
        }
    } catch (error) {
        console.error('刷新数据失败:', error);
    }
}

function renderDevices() {
    const grid = document.getElementById('deviceGrid');
    if (!grid) return;
    
    const start = (currentPage - 1) * pageSize;
    const end = start + pageSize;
    const pageDevices = devices.slice(start, end);
    
    if (pageDevices.length === 0) {
        grid.innerHTML = `
            <div class="empty-state" style="grid-column: 1/-1;">
                <div class="icon">📡</div>
                <h3>获取测试设备中...</h3>
            </div>
        `;
        return;
    }
    
    grid.innerHTML = pageDevices.map(device => {
        const totalCount = device.total_count || 0;
        const completedCount = (device.success || 0) + (device.fail || 0);
        const progressPercent = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;
        
        return `
        <div class="device-card">
            <div class="card-header">
                <span class="ip-address">${device.ip}</span>
                <span class="status-indicator status-${device.status}">${getStatusText(device.status)}</span>
            </div>
            <div class="card-body">
                <div class="info-item">
                    <span class="label">MAC地址</span>
                    <span class="mac-address">${device.mac || '未获取'}</span>
                </div>
                <div class="info-item">
                    <span class="label">测试进度</span>
                    <span>${completedCount}/${totalCount}</span>
                </div>
                <div class="info-item">
                    <span class="label">成功</span>
                    <span style="color: #48bb78;">✅ ${device.success || 0}</span>
                </div>
                <div class="info-item">
                    <span class="label">失败</span>
                    <span style="color: #f56565;">❌ ${device.fail || 0}</span>
                </div>
                ${totalCount > 0 ? `
                    <div class="progress-bar">
                        <div class="progress-fill" style="width: ${progressPercent}%"></div>
                        <span class="progress-text">${progressPercent}%</span>
                    </div>
                ` : ''}
                <div class="message">${device.message || '等待测试...'}</div>
                <div style="font-size: 12px; color: #a0aec0; margin-top: 8px;">
                    更新: ${device.last_update || ''}
                </div>
            </div>
        </div>
        `;
    }).join('');
}

function renderPagination() {
    const container = document.getElementById('pagination');
    if (!container) return;
    
    const totalPages = Math.ceil(devices.length / pageSize);
    
    if (totalPages <= 1) {
        container.innerHTML = '';
        return;
    }
    
    let html = `<button onclick="changePage(${currentPage - 1})" ${currentPage <= 1 ? 'disabled' : ''}>上一页</button>`;
    
    for (let i = 1; i <= totalPages; i++) {
        html += `<button onclick="changePage(${i})" class="${i === currentPage ? 'active' : ''}">${i}</button>`;
    }
    
    html += `<button onclick="changePage(${currentPage + 1})" ${currentPage >= totalPages ? 'disabled' : ''}>下一页</button>`;
    html += `<span style="margin-left: 10px; color: #718096;">共 ${devices.length} 台设备</span>`;
    
    container.innerHTML = html;
}

function changePage(page) {
    const totalPages = Math.ceil(devices.length / pageSize);
    if (page < 1 || page > totalPages) return;
    currentPage = page;
    renderDevices();
    renderPagination();
}

function getStatusText(status) {
    const map = {
        'idle': '空闲',
        'testing': '测试中',
        'success': '成功',
        'fail': '失败'
    };
    return map[status] || status;
}
