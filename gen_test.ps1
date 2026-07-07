$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$basicMd = @"
### basic
## 简介

软件基本介绍

## 正文

# 记忆
- 识别
- - 正则为### ((?:.)*)\n## 简介\n\n((?:.+\n)*)\n## 正文\n\n((?:.+\n)*)
- - - 分组一为名字，二为简介，三为正文
# 回复格式
- 全部为json
- 格式：
- - {
    "thinking":"...",
    "operations":[
            {
                "type":"...",
                "args":[...,...]
            },
            ...
        ]
    }
# 工具
- open_eyes
- - 睁眼
- - 权限：普通玩家及以上
- - 无参数
- - 返回正在睁眼的人
- close_eyes
- - 闭眼
- - 权限：普通玩家及以上
- - 无参数
- - 无返回
- speak
- - 说话（所有人可见）
- - 权限：普通玩家及以上
- - 一个参数，要说的话
- - 无返回
- gesture
- - 手势（和说话差不多，仅有睁眼的可见）
- - 权限：普通玩家及以上
- - 一个参数内容
- - 无返回
- join_room
- - 加入房间
- - 权限：旁观者
- - 一个参数，房间名
- - 无返回
- leave_room
- - 离开房间
- - 权限：普通玩家及以上
- - 无参数
- - 无返回
- kick_user
- - 踢出玩家
- - 权限：管理员及以上
- - 一个参数，玩家名
- - 无返回
- close_room
- - 关闭房间
- - 权限：房主
- - 无参数
- - 无返回
- change_right
- - 修改玩家权限
- - 权限：房主
- - 两个参数，玩家名和权限名
- - 无返回
- set_alias
- - 设置别名/昵称
- - 权限：房主
- - 一个参数，别名
- - 无返回
- set_room_name
- - 设置房间名
- - 权限：房主
- - 一个参数，新房间名
- - 无返回
- random
- - 生成随机数
- - 权限：旁观者、管理员、房主
- - 无参数
- - 返回随机数
- get_room
- - 获取所有房间列表
- - 权限：旁观者
- - 无参数
- - 返回房间名列表
- create_room
- - 创建房间
- - 权限：旁观者
- - 一个参数，房间名（可选）
- - 返回创建的房间名
- status
- - 查看玩家状态***强烈建议在出现输入命令无效时使用
- - 返回所在房间，权限，名字，昵称
- get_memory
- - 获取记忆内容
- - 客户端命令
- - 一个参数，记忆的名字
- - 返回记忆详情
"@

for ($i = 1; $i -le 12; $i++) {
    $dir = Join-Path $projectRoot "tmp_$i"
    $memoriesDir = Join-Path $dir "memories"

    New-Item -ItemType Directory -Path $memoriesDir -Force | Out-Null

    $setting = @{
        id       = [guid]::NewGuid().ToString("N")
        name     = "${i}号"
        api_key  = "sk-c2fd6c6d4150498bb789eaf67b4ea876"
        base_url = "https://api.deepseek.com"
        model    = "deepseek-v4-flash"
        prompt   = "请加入1房间玩狼人杀，法官说话有点慢，请等待"
    }
    $setting | ConvertTo-Json | Set-Content (Join-Path $dir "setting.json") -Encoding utf8

    Set-Content (Join-Path $memoriesDir "basic.md") $basicMd -Encoding utf8

    Write-Host "Created tmp_$i"
}

Write-Host "Done! Generated 12 player directories."
