import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { SessionsConnectionsPanel } from "./SessionsConnectionsPanel";
import type { SessionsState } from "./useSessionsState";

function renderConnection(status: string, supported: boolean, reason?: string) {
  const state = {
    t: (zh: string) => zh,
    isDark: true,
    connections: [{
      id: 1,
      name: "NAS",
      remote_probe_status: status,
      remote_arch: "x86_64",
      remote_os: "Linux",
      enhanced_supported: supported,
      enhanced_probe_error: reason,
      created_at: "2026-12-20",
      updated_at: "2026-12-20",
    }],
    verifyingConnectionIds: {},
  } as unknown as SessionsState;
  return renderToStaticMarkup(<SessionsConnectionsPanel state={state} />);
}

it("已验证但无法增强时保留普通 SSH 和重新验证入口", () => {
  const html = renderConnection("verified", false, "目录不可写");
  expect(html).toContain("普通 SSH 仍可用。目录不可写");
  expect(html).toContain("重新验证");
  expect(html).toContain("启动会话");
  expect(html).not.toContain("验证失败");
});

it("支持增强、验证失败或等待首次探测时不显示增强失败提示", () => {
  expect(renderConnection("verified", true, "旧提示")).toContain("支持增强");
  expect(renderConnection("verified", true, "旧提示")).not.toContain("旧提示");
  expect(renderConnection("failed", false, "旧提示")).not.toContain("普通 SSH 仍可用");
  expect(renderConnection("verified", false)).not.toContain("普通 SSH 仍可用");
});
