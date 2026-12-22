# 防 AI 篡改保护指南（Anti-Tamper）

如果你平时使用 **Claude Code / Cursor / 其他 AI 编程助手** 帮你写代码、跑终端命令，可能会担心一个问题：
> “万一 AI 误判或者发疯，把我的 IP 保护脚本给改了、删了、停了怎么办？”

我们提供 **“双层防篡改”** 方案，哪怕你完全不懂代码，复制粘贴也能配好：

## 第一层：给 AI 工具加“禁区规则”

把 [`claude-settings-deny.example.json`](./claude-settings-deny.example.json) 中的 `permissions.deny` 列表合并到你的 `~/.claude/settings.json` 中。

合并后，Claude Code 将被**硬性禁止**：
- 读取/修改/删除 `ai-ip-guard` 脚本与配置文件；
- 停止或删除开机自启任务；
- 使用 `chflags`（macOS）或 `icacls`（Windows）解锁文件；
- 修改 `settings.json` 本身来偷偷取消禁令。

## 第二层：给文件上“操作系统级只读锁”

即使某个工具绕过了自身规则，操作系统也会直接拒绝写入：

- **macOS**：运行 `bash scripts/lock-macos.sh`（使用系统 `chflags uchg` 不可变标志）。需要改配置时运行 `bash scripts/unlock-macos.sh`。
- **Windows**：运行 `powershell -ExecutionPolicy Bypass -File scripts\lock-windows.ps1`（使用 NTFS 只读与拒绝写入 ACL）。需要改配置时运行 `powershell -ExecutionPolicy Bypass -File scripts\unlock-windows.ps1`。
