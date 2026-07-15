<template>
  <div class="dashboard">
    <header>
      <h1>🎮 游戏聊天室控制面板</h1>
      <div class="status-bar">
        <span :class="['status-dot', connected ? 'connected' : 'disconnected']"></span>
        <span>{{ connected ? '已连接' : '未连接' }}</span>
        <span class="sep">|</span>
        <span>房间数: {{ rooms.length }}</span>
        <span class="sep">|</span>
        <span>玩家总数: {{ totalPlayers }}</span>
        <span class="sep">|</span>
        <span>在线连接: {{ connectionCount }}</span>
      </div>
    </header>

    <div class="refresh-bar">
      <button @click="refresh" :disabled="!connected">刷新</button>
      <label>
        <input type="checkbox" v-model="autoRefresh" />
        自动刷新 ({{ autoRefresh ? `${interval}s` : '关闭' }})
      </label>
    </div>

    <div v-if="!connected" class="loading">
      正在连接服务器...
    </div>

    <div v-else-if="rooms.length === 0" class="empty">
      暂无房间
    </div>

    <div v-else class="rooms">
      <div v-for="room in rooms" :key="room.name" class="room-card">
        <div class="room-header">
          <h2>{{ room.name }}</h2>
          <span class="badge">{{ room.player_count }} 人</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>玩家名</th>
              <th>角色</th>
              <th>别名</th>
              <th>权限</th>
              <th>睁眼状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="player in room.players" :key="player.client_id">
              <td>{{ player.name }}</td>
              <td>
                <span v-if="player.role" class="role-badge">{{ player.role }}</span>
                <span v-else class="role-none">-</span>
              </td>
              <td>{{ player.alias || '-' }}</td>
              <td>
                <span :class="'rights-badge rights-' + player.rights.toLowerCase()">
                  {{ player.rights }}
                </span>
              </td>
              <td>
                <span :class="['eye-status', player.is_open_eyes ? 'open' : 'closed']">
                  {{ player.is_open_eyes ? '👁 睁眼' : '😝 闭眼' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { io } from 'socket.io-client'

const rooms = ref([])
const connected = ref(false)
const connectionCount = ref(0)
const autoRefresh = ref(true)
const interval = ref(5)

let socket = null
let timer = null

const totalPlayers = computed(() =>
  rooms.value.reduce((sum, r) => sum + r.player_count, 0)
)

function refresh() {
  if (socket && connected.value) {
    socket.emit('dashboard')
  }
}

function onDashboard(data) {
  try {
    const d = typeof data === 'string' ? JSON.parse(data) : data
    rooms.value = d.rooms || d
    connectionCount.value = d.connection_count ?? 0
  } catch {
    console.error('Failed to parse dashboard data')
  }
}

onMounted(() => {
  const opts = {}
  const sid = localStorage.getItem('dashboard_client_id')
  if (sid) {
    opts.auth = { id: sid, role: 'dashboard' }
  } else {
    const id = 'dashboard-' + Date.now()
    localStorage.setItem('dashboard_client_id', id)
    opts.auth = { id, name: 'Dashboard', role: 'dashboard' }
  }

  socket = io(opts)

  socket.on('connect', () => {
    connected.value = true
    refresh()
  })

  socket.on('disconnect', () => {
    connected.value = false
  })

  socket.on('connect_error', () => {
    connected.value = false
  })

  socket.on('dashboard', onDashboard)

  timer = setInterval(() => {
    if (autoRefresh.value && connected.value) {
      refresh()
    }
  }, interval.value * 1000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
  if (socket) socket.close()
})
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: #0f172a;
  color: #e2e8f0;
  min-height: 100vh;
}

.dashboard {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
}

header {
  margin-bottom: 20px;
}

header h1 {
  font-size: 24px;
  margin-bottom: 8px;
  color: #f1f5f9;
}

.status-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  color: #94a3b8;
}

.status-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}

.status-dot.connected {
  background: #22c55e;
  box-shadow: 0 0 8px #22c55e88;
}

.status-dot.disconnected {
  background: #ef4444;
  box-shadow: 0 0 8px #ef444488;
}

.sep {
  color: #334155;
}

.refresh-bar {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 20px;
}

.refresh-bar button {
  padding: 6px 16px;
  border: 1px solid #334155;
  border-radius: 6px;
  background: #1e293b;
  color: #e2e8f0;
  cursor: pointer;
  font-size: 14px;
}

.refresh-bar button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.refresh-bar button:hover:not(:disabled) {
  background: #334155;
}

.refresh-bar label {
  font-size: 14px;
  color: #94a3b8;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
}

.loading,
.empty {
  text-align: center;
  padding: 60px 0;
  color: #64748b;
  font-size: 16px;
}

.rooms {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.room-card {
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 12px;
  overflow: hidden;
}

.room-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  background: #0f172a;
  border-bottom: 1px solid #334155;
}

.room-header h2 {
  font-size: 16px;
  font-weight: 600;
  color: #f1f5f9;
  word-break: break-all;
}

.badge {
  font-size: 12px;
  padding: 2px 10px;
  border-radius: 10px;
  background: #3b82f6;
  color: #fff;
  white-space: nowrap;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th {
  text-align: left;
  padding: 10px 20px;
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  background: #1e293b;
  border-bottom: 1px solid #334155;
}

td {
  padding: 10px 20px;
  font-size: 14px;
  border-bottom: 1px solid #1e293b;
}

tr:last-child td {
  border-bottom: none;
}

tr:hover td {
  background: #1a2332;
}

.role-badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  background: #8b5cf622;
  color: #a78bfa;
  border: 1px solid #8b5cf644;
  font-weight: 500;
}

.role-none {
  color: #475569;
}

.rights-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 500;
}

.rights-owner {
  background: #f59e0b22;
  color: #f59e0b;
  border: 1px solid #f59e0b44;
}

.rights-admin {
  background: #3b82f622;
  color: #3b82f6;
  border: 1px solid #3b82f644;
}

.rights-common {
  background: #22c55e22;
  color: #22c55e;
  border: 1px solid #22c55e44;
}

.rights-bystander {
  background: #64748b22;
  color: #94a3b8;
  border: 1px solid #64748b44;
}

.eye-status {
  font-weight: 500;
}

.eye-status.open {
  color: #22c55e;
}

.eye-status.closed {
  color: #f87171;
}
</style>
