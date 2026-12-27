# DeepSeek 客户端使用说明

1. 打开 DeepSeek 客户端或网页版，新建对话（或进入自定义助手的系统指令栏）。
2. 复制同目录 [`system-prompt.txt`](./system-prompt.txt) 的全部内容发送给 DeepSeek。
3. 按照 DeepSeek 给出的每步 1~2 条命令，在终端执行并把输出结果贴回给 DeepSeek。
4. **注意**：绝不要粘贴包含 token 的订阅链接、密码或 UUID。
5. 如需命令行快速导出最新版本，可运行：
   ```bash
   python3 scripts/ai-ip-guard-ctl.py export-prompt deepseek
   ```
