# 豆包客户端（工作模式 / Work Mode）使用说明

1. 打开豆包桌面客户端，切换至 **工作模式 (Work Mode)**。
2. 将 `ai-ip-guard` 仓库文件夹添加/授权给工作模式（如当前版本未开放本地目录执行，也可纯对话引导执行）。
3. 复制同目录 [`work-mode-prompt.txt`](./work-mode-prompt.txt) 全部内容发给豆包。
4. 按阶段 1 → 5 回复 **“确认安装” / 节点编号 / “确认应用”** 即可稳妥完成配置。
5. 如需命令行快速导出最新版本，可运行：
   ```bash
   python3 scripts/ai-ip-guard-ctl.py export-prompt doubao
   ```
