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
    "PROCESS-NAME,Claude,AI-Guard",
    "PROCESS-NAME,Claude.exe,AI-Guard",
    "PROCESS-NAME,Claude Helper,AI-Guard",
    "PROCESS-NAME,claude,AI-Guard",
  ];

  config.rules = config.rules || [];
  const existingSet = new Set(config.rules);
  const toPrepend = guardRules.filter((r) => !existingSet.has(r));
  config.rules = [...toPrepend, ...config.rules];

  return config;
}
