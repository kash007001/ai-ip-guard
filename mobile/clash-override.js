/**
 * AI IP Guard — Clash Verge / FlClash / Clash Party 一键覆写脚本
 *
 * 使用方法（零门槛，订阅更新也不会失效）：
 * 1. 打开 Clash Verge Rev / FlClash / Clash Party -> 订阅 -> 覆写脚本 (Script / Override)
 * 2. 粘贴本文件全部内容并启用
 * 3. 在代理页面找到自动生成的「AI-Guard」策略组，选中你自己的干净节点即可！
 *    注意：AI-Guard 故意不包含 DIRECT，节点不可用时选 REJECT 即可彻底断网防漏。
 */

function main(config) {
  if (!config || typeof config !== "object") return config;

  // 1. 收集订阅中所有可用节点名（排除 DIRECT / REJECT / 常见信息提示节点）
  const allNodes = (config.proxies || [])
    .map((p) => p && p.name)
    .filter(
      (name) =>
        name &&
        !/^(DIRECT|REJECT)$/i.test(name) &&
        !/(剩余流量|套餐到期|官网|重置|更新订阅|Expire|Traffic)/i.test(name)
    );

  // 2. 创建或更新 AI-Guard 策略组（仅放你的节点 + REJECT，绝不放 DIRECT）
  config["proxy-groups"] = config["proxy-groups"] || [];
  const exists = config["proxy-groups"].some((g) => g && g.name === "AI-Guard");
  if (!exists) {
    config["proxy-groups"].unshift({
      name: "AI-Guard",
      type: "select",
      proxies: [...allNodes, "REJECT"],
    });
  }

  // 3. 在 rules 最顶部注入防漏规则（QUIC 拦截 + 核心域名 + 进程名兜底）
  const guardRules = [
    "AND,((NETWORK,UDP),(DST-PORT,3478)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,19302)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,claude.ai)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,anthropic.com)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,claude.com)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,claudeduet.com)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,claudeusercontent.com)),REJECT",
    "AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,accounts.google.com)),REJECT",
    "DOMAIN-SUFFIX,claude.ai,AI-Guard",
    "DOMAIN-SUFFIX,anthropic.com,AI-Guard",
    "DOMAIN-SUFFIX,claude.com,AI-Guard",
    "DOMAIN-SUFFIX,claudeduet.com,AI-Guard",
    "DOMAIN-SUFFIX,claudeusercontent.com,AI-Guard",
    "DOMAIN-SUFFIX,anthropic.statuspage.io,AI-Guard",
    "DOMAIN-KEYWORD,anthropic,AI-Guard",
    "DOMAIN-KEYWORD,claude,AI-Guard",
    // 登录 / 支付 / KYC / 人机验证关联域名，保持与 AI 同一出口 IP
    "DOMAIN-SUFFIX,accounts.google.com,AI-Guard",
    "DOMAIN-SUFFIX,oauth2.googleapis.com,AI-Guard",
    "DOMAIN-SUFFIX,withpersona.com,AI-Guard",
    "DOMAIN-SUFFIX,stripe.com,AI-Guard",
    "DOMAIN-SUFFIX,stripe.network,AI-Guard",
    "DOMAIN-SUFFIX,challenges.cloudflare.com,AI-Guard",
    "DOMAIN-SUFFIX,arkoselabs.com,AI-Guard",
    // 特性开关 / 风控 SDK 域名（防止 DNS / 出口 IP 与 AI 会话不一致）
    "DOMAIN-SUFFIX,statsig.com,AI-Guard",
    "DOMAIN-SUFFIX,statsigapi.net,AI-Guard",
    "DOMAIN-SUFFIX,featuregates.org,AI-Guard",
    "DOMAIN-SUFFIX,prodregistryv2.org,AI-Guard",
    "DOMAIN-SUFFIX,sift.com,AI-Guard",
    "DOMAIN-SUFFIX,siftscience.com,AI-Guard",
    "DOMAIN-SUFFIX,datadoghq.com,AI-Guard",
    "DOMAIN-SUFFIX,browser-intake-datadoghq.com,AI-Guard",
    "DOMAIN-SUFFIX,intercom.io,AI-Guard",
    "DOMAIN-SUFFIX,intercomcdn.com,AI-Guard",
    // 纯第三方遥测 / 崩溃上报硬阻断（置于 PROCESS-NAME 之前，不动 statsig/featuregates/datadog）
    "DOMAIN-SUFFIX,sentry.io,REJECT",
    "DOMAIN-SUFFIX,honeycomb.io,REJECT",
    "DOMAIN-SUFFIX,posthog.com,REJECT",
    "DOMAIN-SUFFIX,amplitude.com,REJECT",
    "DOMAIN-SUFFIX,usefathom.com,REJECT",
    "DOMAIN-SUFFIX,segment.io,REJECT",
    "DOMAIN-SUFFIX,segment.com,REJECT",
    "DOMAIN-SUFFIX,braze.com,REJECT",
    // 公共 Wi-Fi 强制门户探测与常见认证页（星巴克迈外迪等）保持直连
    "GEOSITE,connectivity-check,DIRECT",
    "DOMAIN,captive.apple.com,DIRECT",
    "DOMAIN,connectivitycheck.gstatic.com,DIRECT",
    "DOMAIN,connectivitycheck.android.com,DIRECT",
    "DOMAIN,www.msftconnecttest.com,DIRECT",
    "DOMAIN,www.msftncsi.com,DIRECT",
    "DOMAIN,detectportal.firefox.com,DIRECT",
    "DOMAIN,neverssl.com,DIRECT",
    "DOMAIN-SUFFIX,wiwide.net,DIRECT",
    "DOMAIN-SUFFIX,wiwide.com,DIRECT",
    "PROCESS-NAME,Claude,AI-Guard",
    "PROCESS-NAME,Claude.exe,AI-Guard",
    "PROCESS-NAME,Claude Helper,AI-Guard",
    "PROCESS-NAME,claude,AI-Guard",
  ];

  config.rules = config.rules || [];
  const existingSet = new Set(config.rules);
  const toPrepend = guardRules.filter((r) => !existingSet.has(r));
  config.rules = [...toPrepend, ...config.rules];

  // 4. 若用户启用了 DNS 配置，则同步补齐公共 Wi-Fi fake-ip-filter（避免认证页被分配 198.18.x.x）
  if (config.dns && typeof config.dns === "object") {
    const captiveFilters = [
      "GEOSITE,connectivity-check,real-ip",
      "DOMAIN,captive.apple.com,real-ip",
      "DOMAIN,neverssl.com,real-ip",
      "DOMAIN-SUFFIX,wiwide.net,real-ip",
      "DOMAIN-SUFFIX,wiwide.com,real-ip",
    ];
    const currentFilters = Array.isArray(config.dns["fake-ip-filter"])
      ? config.dns["fake-ip-filter"]
      : [];
    const matchTail = currentFilters.filter((r) => /^MATCH,/i.test(r));
    const head = currentFilters.filter((r) => !/^MATCH,/i.test(r));
    config.dns["fake-ip-filter"] = [...new Set([...head, ...captiveFilters, ...matchTail])];
  }

  return config;
}
