import React from "react";
import { Info } from "lucide-react";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Input } from "../../components/Input";
import type { SessionsState } from "./useSessionsState";

type SessionsConnectionsPanelProps = {
  state: SessionsState;
};

function getProbeStatusLabel(state: SessionsState, status?: string) {
  if (status === "verifying") return state.t("验证中", "Verifying");
  if (status === "verified") return state.t("已验证", "Verified");
  if (status === "failed") return state.t("验证失败", "Verification failed");
  if (status === "stale") return state.t("可能已过期", "May be stale");
  return state.t("未验证", "Unverified");
}

function getProbeStatusClass(state: SessionsState, status?: string) {
  if (status === "verified") {
    return state.isDark ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-200" : "border-emerald-200 bg-emerald-50 text-emerald-700";
  }
  if (status === "failed") {
    return state.isDark ? "border-rose-400/40 bg-rose-500/10 text-rose-200" : "border-rose-200 bg-rose-50 text-rose-700";
  }
  if (status === "stale") {
    return state.isDark ? "border-amber-400/40 bg-amber-500/10 text-amber-200" : "border-amber-200 bg-amber-50 text-amber-700";
  }
  if (status === "verifying") {
    return state.isDark ? "border-sky-400/40 bg-sky-500/10 text-sky-200" : "border-sky-200 bg-sky-50 text-sky-700";
  }
  return state.isDark ? "border-slate-600 bg-slate-800 text-slate-300" : "border-slate-200 bg-slate-100 text-slate-600";
}

export function SessionsConnectionsPanel({ state }: SessionsConnectionsPanelProps) {
  const createNameId = React.useId();
  const createHostId = React.useId();
  const createPortId = React.useId();
  const createUsernameId = React.useId();
  const createPasswordId = React.useId();
  const createPrivateKeyId = React.useId();
  const createKeyPassphraseId = React.useId();
  const editNameId = React.useId();
  const editHostId = React.useId();
  const editPortId = React.useId();
  const editUsernameId = React.useId();
  const editPasswordId = React.useId();
  const editPrivateKeyId = React.useId();
  const editKeyPassphraseId = React.useId();
  const fieldLabelClassName = `mb-1 block text-xs font-medium ${state.isDark ? "text-slate-300" : "text-slate-700"}`;

  return (
    <Card
      title={state.t("新增 SSH 连接", "New SSH Connection")}
      description={state.t("保存连接信息并发起会话", "Save connection details and start sessions")}
      className={!state.isDark ? "bg-white border-slate-200 shadow-sm" : ""}
      titleClassName={!state.isDark ? "text-slate-900" : ""}
      descClassName={!state.isDark ? "text-slate-500" : ""}
    >
      <div className="space-y-4">
        <Button
          variant={state.showCreateForm ? "secondary" : "primary"}
          lightMode={!state.isDark}
          onClick={() => state.setShowCreateForm((prev) => !prev)}
          className="w-full"
        >
          {state.showCreateForm ? state.t("收起表单", "Hide form") : state.t("新增连接", "New connection")}
        </Button>
        {state.showCreateForm ? (
          <form className="space-y-4" onSubmit={state.handleCreateConnection}>
            <div
              className={`rounded-md border px-3 py-2 text-sm ${
                state.isDark
                  ? "border-amber-500/40 bg-amber-500/10 text-amber-100"
                  : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              {state.t(
                "请确保该项目所运行的机器可以访问到目标连接。",
                "Make sure the machine running this project can reach the target connection."
              )}
            </div>
            <div>
              <label htmlFor={createNameId} className={fieldLabelClassName}>
                {state.t("连接名称", "Connection name")}
              </label>
              <Input
                id={createNameId}
                placeholder={state.t("例如：生产服务器", "Example: production server")}
                value={state.form.name}
                onChange={(event) => state.setForm({ ...state.form, name: event.target.value })}
                className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
              />
            </div>
            <div>
              <label htmlFor={createHostId} className={fieldLabelClassName}>
                {state.t("主机", "Host")}
              </label>
              <Input
                id={createHostId}
                placeholder={state.t("主机 IP 或域名", "Host IP or domain")}
                value={state.form.host}
                onChange={(event) => state.setForm({ ...state.form, host: event.target.value })}
                className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
              />
            </div>
            <div>
              <label htmlFor={createPortId} className={fieldLabelClassName}>
                {state.t("端口", "Port")}
              </label>
              <Input
                id={createPortId}
                placeholder="22"
                type="number"
                value={state.form.port}
                onChange={(event) => state.setForm({ ...state.form, port: Number(event.target.value) })}
                className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
              />
            </div>
            <div>
              <label htmlFor={createUsernameId} className={fieldLabelClassName}>
                {state.t("用户名", "Username")}
              </label>
              <Input
                id={createUsernameId}
                placeholder={state.t("登录用户名", "Login username")}
                value={state.form.username}
                onChange={(event) => state.setForm({ ...state.form, username: event.target.value })}
                className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
              />
            </div>
            <div className="flex gap-2">
              <Button
                type="button"
                variant={state.form.auth_type === "password" ? "primary" : "secondary"}
                lightMode={!state.isDark}
                onClick={() => state.setForm({ ...state.form, auth_type: "password" })}
                aria-pressed={state.form.auth_type === "password"}
              >
                {state.t("密码", "Password")}
              </Button>
              <Button
                type="button"
                variant={state.form.auth_type === "private_key" ? "primary" : "secondary"}
                lightMode={!state.isDark}
                onClick={() => state.setForm({ ...state.form, auth_type: "private_key" })}
                aria-pressed={state.form.auth_type === "private_key"}
              >
                {state.t("私钥", "Private key")}
              </Button>
            </div>
            {state.form.auth_type === "password" ? (
              <div>
                <label htmlFor={createPasswordId} className={fieldLabelClassName}>
                  {state.t("密码", "Password")}
                </label>
                <Input
                  id={createPasswordId}
                  placeholder={state.t("输入登录密码", "Enter login password")}
                  type="password"
                  value={state.form.password}
                  onChange={(event) => state.setForm({ ...state.form, password: event.target.value })}
                  className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                />
              </div>
            ) : (
              <>
                <div>
                  <label htmlFor={createPrivateKeyId} className={fieldLabelClassName}>
                    {state.t("私钥", "Private key")}
                  </label>
                  <textarea
                    id={createPrivateKeyId}
                    className={`min-h-[120px] w-full rounded-md border px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-400 ${state.isDark ? "border-slate-700 bg-slate-900 text-slate-100 placeholder:text-slate-500" : "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400"}`}
                    placeholder={state.t("粘贴私钥内容", "Paste private key content")}
                    value={state.form.private_key}
                    onChange={(event) => state.setForm({ ...state.form, private_key: event.target.value })}
                  />
                </div>
                <div>
                  <label htmlFor={createKeyPassphraseId} className={fieldLabelClassName}>
                    {state.t("私钥密码（可选）", "Private key passphrase (optional)")}
                  </label>
                  <Input
                    id={createKeyPassphraseId}
                    placeholder={state.t("输入私钥密码", "Enter private key passphrase")}
                    type="password"
                    value={state.form.key_passphrase}
                    onChange={(event) => state.setForm({ ...state.form, key_passphrase: event.target.value })}
                    className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                  />
                </div>
              </>
            )}
            <Button type="submit" lightMode={!state.isDark} className="w-full">
              {state.t("保存连接", "Save connection")}
            </Button>
          </form>
        ) : null}
      </div>
      <div className={`mt-6 pt-6 space-y-3 ${state.isDark ? "border-t border-slate-700" : "border-t border-slate-200"}`}>
        <p className={`text-sm font-semibold ${state.isDark ? "text-slate-200" : "text-slate-700"}`}>{state.t("已保存连接", "Saved connections")}</p>
        {state.connections.map((conn) => (
          <div key={conn.id} className={`rounded-md border p-3 text-sm ${state.isDark ? "border-slate-700 bg-slate-900/60 text-slate-300" : "border-slate-200 bg-slate-50 text-slate-600"}`}>
            {state.editingConnection?.id === conn.id ? (
              <form className="space-y-3" onSubmit={state.handleUpdateConnection}>
                <div>
                  <label htmlFor={editNameId} className={fieldLabelClassName}>
                    {state.t("连接名称", "Connection name")}
                  </label>
                  <Input
                    id={editNameId}
                    placeholder={state.t("例如：生产服务器", "Example: production server")}
                    value={state.editForm.name}
                    onChange={(event) => state.setEditForm({ ...state.editForm, name: event.target.value })}
                    className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                  />
                </div>
                <div>
                  <label htmlFor={editHostId} className={fieldLabelClassName}>
                    {state.t("主机", "Host")}
                  </label>
                  <Input
                    id={editHostId}
                    placeholder={state.t("主机 IP 或域名", "Host IP or domain")}
                    value={state.editForm.host}
                    onChange={(event) => state.setEditForm({ ...state.editForm, host: event.target.value })}
                    className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                  />
                </div>
                <div>
                  <label htmlFor={editPortId} className={fieldLabelClassName}>
                    {state.t("端口", "Port")}
                  </label>
                  <Input
                    id={editPortId}
                    placeholder="22"
                    type="number"
                    value={state.editForm.port}
                    onChange={(event) => state.setEditForm({ ...state.editForm, port: Number(event.target.value) })}
                    className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                  />
                </div>
                <div>
                  <label htmlFor={editUsernameId} className={fieldLabelClassName}>
                    {state.t("用户名", "Username")}
                  </label>
                  <Input
                    id={editUsernameId}
                    placeholder={state.t("登录用户名", "Login username")}
                    value={state.editForm.username}
                    onChange={(event) => state.setEditForm({ ...state.editForm, username: event.target.value })}
                    className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                  />
                </div>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant={state.editForm.auth_type === "password" ? "primary" : "secondary"}
                    lightMode={!state.isDark}
                    onClick={() => state.setEditForm({ ...state.editForm, auth_type: "password" })}
                    aria-pressed={state.editForm.auth_type === "password"}
                  >
                    {state.t("密码", "Password")}
                  </Button>
                  <Button
                    type="button"
                    variant={state.editForm.auth_type === "private_key" ? "primary" : "secondary"}
                    lightMode={!state.isDark}
                    onClick={() => state.setEditForm({ ...state.editForm, auth_type: "private_key" })}
                    aria-pressed={state.editForm.auth_type === "private_key"}
                  >
                    {state.t("私钥", "Private key")}
                  </Button>
                </div>
                <p className={`text-xs ${state.isDark ? "text-slate-500" : "text-slate-400"}`}>{state.t("留空则保持原凭据不变", "Leave empty to keep original credentials")}</p>
                {state.editForm.auth_type === "password" ? (
                  <div>
                    <label htmlFor={editPasswordId} className={fieldLabelClassName}>
                      {state.t("新密码（可选）", "New password (optional)")}
                    </label>
                    <Input
                      id={editPasswordId}
                      placeholder={state.t("留空则保持原密码", "Leave empty to keep current password")}
                      type="password"
                      value={state.editForm.password}
                      onChange={(event) => state.setEditForm({ ...state.editForm, password: event.target.value })}
                      className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                    />
                  </div>
                ) : (
                  <>
                    <div>
                      <label htmlFor={editPrivateKeyId} className={fieldLabelClassName}>
                        {state.t("新私钥（可选）", "New private key (optional)")}
                      </label>
                      <textarea
                        id={editPrivateKeyId}
                        className={`min-h-[80px] w-full rounded-md border px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-400 ${state.isDark ? "border-slate-700 bg-slate-900 text-slate-100 placeholder:text-slate-500" : "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400"}`}
                        placeholder={state.t("留空则保持原私钥", "Leave empty to keep current private key")}
                        value={state.editForm.private_key}
                        onChange={(event) => state.setEditForm({ ...state.editForm, private_key: event.target.value })}
                      />
                    </div>
                    <div>
                      <label htmlFor={editKeyPassphraseId} className={fieldLabelClassName}>
                        {state.t("私钥密码（可选）", "Private key passphrase (optional)")}
                      </label>
                      <Input
                        id={editKeyPassphraseId}
                        placeholder={state.t("输入私钥密码", "Enter private key passphrase")}
                        type="password"
                        value={state.editForm.key_passphrase}
                        onChange={(event) => state.setEditForm({ ...state.editForm, key_passphrase: event.target.value })}
                        className={!state.isDark ? "border-slate-300 bg-white text-slate-900 placeholder:text-slate-400" : ""}
                      />
                    </div>
                  </>
                )}
                <div className="flex gap-2">
                  <Button type="submit" variant="primary" lightMode={!state.isDark}>
                    {state.t("保存", "Save")}
                  </Button>
                  <Button type="button" variant="ghost" lightMode={!state.isDark} onClick={() => state.setEditingConnection(null)}>
                    {state.t("取消", "Cancel")}
                  </Button>
                </div>
              </form>
            ) : (
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  <p className={`text-base font-semibold ${state.isDark ? "text-slate-100" : "text-slate-800"}`}>{conn.name}</p>
                  <p className={`text-xs ${state.isDark ? "text-slate-400" : "text-slate-500"}`}>
                    {conn.username}@{conn.host}:{conn.port}
                  </p>
                  <p className={`text-xs ${state.isDark ? "text-slate-500" : "text-slate-400"}`}>
                    {state.t("创建", "Created")}: {new Date(conn.created_at).toLocaleString()} | {state.t("更新", "Updated")}: {new Date(conn.updated_at).toLocaleString()}
                  </p>
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-semibold ${getProbeStatusClass(state, conn.remote_probe_status)}`}>
                      {getProbeStatusLabel(state, conn.remote_probe_status)}
                    </span>
                    {conn.remote_probe_status === "verified" && conn.remote_arch && conn.remote_os ? (
                      <span className={`text-xs ${state.isDark ? "text-slate-400" : "text-slate-500"}`}>
                        {conn.remote_os} {conn.remote_arch}
                        {conn.enhanced_supported ? ` · ${state.t("支持增强", "Enhanced supported")}` : ""}
                      </span>
                    ) : null}
                    {conn.remote_probe_status === "failed" && conn.remote_probe_error ? (
                      <button
                        type="button"
                        className={`inline-flex h-11 w-11 items-center justify-center rounded-full border transition focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${state.isDark ? "border-rose-400/50 text-rose-200 hover:bg-rose-500/10" : "border-rose-300 text-rose-700 hover:bg-rose-50"}`}
                        title={conn.remote_probe_error}
                        aria-label={state.t("查看验证失败原因", "View verification failure reason")}
                        onClick={() => state.push(conn.remote_probe_error || state.t("验证失败", "Verification failed"))}
                      >
                        <Info className="h-4 w-4" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                  {conn.remote_probe_status === "failed" && conn.remote_probe_error ? (
                    <p className={`text-xs ${state.isDark ? "text-rose-200" : "text-rose-700"}`}>
                      {conn.remote_probe_error}
                    </p>
                  ) : null}
                  {conn.remote_probe_status === "verified" && !conn.enhanced_supported && conn.enhanced_probe_error ? (
                    <p className={`break-words text-xs leading-5 ${state.isDark ? "text-amber-200" : "text-amber-800"}`}>
                      {state.t("普通 SSH 仍可用。", "Standard SSH is still available. ")}
                      {conn.enhanced_probe_error}
                    </p>
                  ) : null}
                  {conn.remote_probe_checked_at ? (
                    <p className={`text-xs ${state.isDark ? "text-slate-500" : "text-slate-400"}`}>
                      {state.t("最近验证", "Last verified")}: {new Date(conn.remote_probe_checked_at).toLocaleString()}
                    </p>
                  ) : null}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    lightMode={!state.isDark}
                    loading={state.connectingId === conn.id}
                    disabled={state.connectingId !== null}
                    onClick={() => state.handleCreateSession(conn.id)}
                  >
                    {state.t("启动会话", "Start session")}
                  </Button>
                  {conn.remote_probe_status === "failed" || conn.remote_probe_status === "stale" || conn.remote_probe_status === "verifying" ? (
                    <Button
                      variant="ghost"
                      lightMode={!state.isDark}
                      disabled={state.connectingId !== null}
                      onClick={() => state.handleCreateSession(conn.id, { force: true })}
                    >
                      {state.t("强制启动", "Force start")}
                    </Button>
                  ) : null}
                  <Button
                    variant="ghost"
                    lightMode={!state.isDark}
                    loading={Boolean(state.verifyingConnectionIds[conn.id])}
                    onClick={() => state.handleVerifyConnection(conn.id)}
                  >
                    {state.t("重新验证", "Verify")}
                  </Button>
                  <Button variant="ghost" lightMode={!state.isDark} onClick={() => state.handleEditConnection(conn)}>
                    {state.t("编辑", "Edit")}
                  </Button>
                  <Button variant="ghost" lightMode={!state.isDark} onClick={() => state.setDeleteConfirm({ type: "connection", id: conn.id, name: conn.name })}>
                    {state.t("删除", "Delete")}
                  </Button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </Card>
  );
}
