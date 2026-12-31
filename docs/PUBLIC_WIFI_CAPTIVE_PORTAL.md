# 公共 Wi-Fi 登录（星巴克 / 机场 / 酒店）与防泄露兼容指南

在同时启用 **Clash TUN + Fake-IP + PF 防火墙 + DNS 锁 + LuLu** 的高强度防护环境下，连接公共 Wi-Fi（强制门户 / Captive Portal）常会遇到以下 **5 个真实坑点**。本文给出经实测验证的完整排查与处理方法。

---

## 常见 5 个坑点与根因

1. **认证域名被分配 Fake-IP（`198.18.x.x`）**
   - 如中国星巴克 / 商场常用的迈外迪认证域名 `*.wiwide.net`、`*.wiwide.com`，未加入 `DIRECT` 与 `fake-ip-filter` 时会被送入代理导致超时。
   - **修复**：已同步加入 `mobile/clash-override.js`（`captive.apple.com`、`wiwide.net`、`wiwide.com`、`neverssl.com` 等）。

2. **退出 Clash 后报“无法找到 `captive.apple.com` 的 DNS 地址”**
   - 若本机启用了防 DNS 泄露守护（如在 `lo0` 绑定 `114.114.114.114/32` 并将 Wi-Fi DNS 锁定到 `127.0.0.1` / `114.114.114.114`），直接退出 Clash 会导致 53 端口无人监听。
   - **修复**：登录公共 Wi-Fi 时**保持 Clash 开启但临时切换 `tun.enable=false`**，并临时将 Wi-Fi DNS 设为 `Empty`（自动使用当前路由器 DHCP DNS），登录后立即恢复。

3. **Clash Verge 的 `enable_proxy_guard: true` 会每 30 秒偷偷重开系统代理**
   - 手动关掉 Wi-Fi 系统代理后，30 秒后会自动恢复 `127.0.0.1:7897`，导致认证浏览器报“未接入互联网”。
   - **修复**：认证期间持续压制系统代理开关，完成后再恢复。

4. **LuLu 防火墙拦截全部浏览器导致 `ERR_INVALID_HANDLE`**
   - 若 LuLu 同时 `BLOCK` 了 `Chrome`、`Firefox` 和 `Safari`，即使 PF 与 TUN 已临时放行，浏览器在加载 `https://...wiwide.net:8077` 的最后一刻仍会被拦死。
   - **安全验证**：确保 `Claude`、`Claude Helper`、`claude` 三组规则始终严格仅放行：
     ```regex
     ^(127\.0\.0\.1|::1|localhost|198\.1[89]\.[0-9]{1,3}\.[0-9]{1,3})$
     ```
     其余所有公网 IP 与端口全部 `BLOCK`。这样即使临时在 LuLu 放行 `Safari` 完成登录（或登录完再改回 `BLOCK`），Claude 依然绝对不可能直连公网。

5. **换 Wi-Fi 后微信 / 抖音提示“无网络”**
   - 原因通常是残留了指向**上一个 Wi-Fi 旧网关**的静态主机路由（`UGHS`）。
   - **一键清理**（保留当前 DHCP 物理网关）：
     ```bash
     sudo sh -c 'GW=$(ipconfig getpacket en0 | awk -F"[{}]" "/router/{gsub(/,/,\" \",\$2); print \$2}" | awk "{print \$1}"); netstat -rn -f inet | awk -v gw="$GW" "\$3 ~ /S/ && \$4==\"en0\" && \$2 ~ /^[0-9.]+$/ && \$2 != gw {print \$1}" | while read ip; do route -n delete -host "$ip" >/dev/null 2>&1 || true; done'
     ```

---

## 推荐登录步骤

1. 先连上公共 Wi-Fi（星巴克 / 机场 / 酒店）；
2. 若 LuLu 拦截了 Safari，临时将 `Safari` 设为 `Allow`（**绝不要动 `Claude` / `Chrome` / `Firefox` 规则**）；
3. 临时关闭 PF / `dnsguard` / Clash TUN / 压制系统代理，并将 Wi-Fi DNS 设为 `Empty`，用 Safari 打开 `http://neverssl.com` 完成认证；
4. 认证成功后恢复 PF / `dnsguard` / DNS / Clash TUN / 系统代理（需要时可将 Safari 改回 `BLOCK`）。

---

## Claude Code 代理环境变量隐匿（2026 加固）

在已启用 **Clash TUN + LuLu（仅放行 `198.18/19.x.x`）+ PF** 的前提下，可使用 `safe_launch.py` 的新参数隐藏 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量特征并关闭非必要遥测：

```bash
python3 launchers/safe_launch.py \
  --proxy http://127.0.0.1:7897 \
  --no-proxy-env \
  --disable-telemetry \
  --trace-hosts api.anthropic.com,claude.ai \
  -- claude
```

---

## Windows 端公共 Wi-Fi 登录指南

1. `mobile/clash-override.js` 跨平台通用，已同步包含 Windows 探测域名（`www.msftconnecttest.com`、`www.msftncsi.com`）、星巴克迈外迪（`wiwide.net` / `wiwide.com`）直连以及 `Claude.exe` + 15 个遥测域名锁定 `AI-Guard`。
2. 连上星巴克 / 机场 / 酒店 Wi-Fi 后，直接运行一键脚本临时放行并打开认证页，登录完按回车自动恢复 Clash TUN 与系统代理：
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\public-wifi-login-windows.ps1
   ```
3. 若 Windows 端启用了 Clash Verge Rev 的 `Proxy Guard`（系统代理守卫），认证期间可临时在托盘关闭系统代理守卫，认证后再开启；若微信 PC 版语音/视频卡顿，建议在 Clash 规则顶部保留 `GEOIP,CN,DIRECT`（国内 UDP 3478/5349 直连）。
