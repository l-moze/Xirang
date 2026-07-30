# interactive-browser 沙箱镜像

浏览器场景生产主线的**功能 PoC 骨架**（见 `docs/design-phase2.md` P-SANDBOX-3/5、`docs/spec-phase2.md` §7.2）。当前不是可用平台 profile。
容器内仅 Chrome + 一个 CDP 出口，**无桌面 / 无窗口管理器 / 无远程桌面服务**。

- Agent 通过 CDP / DOM / Accessibility / 扩展做协议级精细控制，不依赖视觉。
- 用户观察走 CDP `Page.startScreencast` 截帧到 Xirang 前端 Canvas，接管走 CDP `Input.dispatch*`。
- CDP 端口仅监听 `127.0.0.1`，**不直接暴露容器端口**，必须经控制面的 CDP Broker 中转
  （鉴权、审计、会话锁、下载策略、PII 过滤）。

浏览器以外的真实 GUI 程序未来走兼容 profile `interactive-desktop`；该镜像尚未在仓库内建立和复现，不走本 profile。

## 文件

- `Dockerfile` — Ubuntu 24.04 + Google Chrome 官方 .deb（自带 SUID sandbox helper）。
- `start-browser.sh` — 启动 Chrome，开 CDP 端口。默认 `--headless=new`；`XIRANG_BROWSER_MODE=xvfb`
  切换到 Xvfb + headed（需整屏捕获 / 反 headless 指纹时）。
- `xirang-chrome-seccomp.json` — **仅供 PoC** 的全允许 seccomp，用来验证 Chrome 自身 userns sandbox 可行；不是生产白名单。

## 构建

Google Chrome .deb 不随仓库分发，构建前放到构建上下文（或用 `--build-arg CHROME_DEB=` 指定）：

```sh
curl -fsSL -o sandbox/browser/google-chrome-stable.deb \
  https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
docker build -t xirang-interactive-browser:dev sandbox/browser
```

## PoC 运行约束

与 `headless-code` 一致，以下均由平台在创建容器时强制，避免用户镜像侧规避：

- `--user 10001:10001`、`--read-only`（`/config` 挂 task-scoped named volume，`/tmp`、`/dev/shm` 用 tmpfs）
- `--cap-drop=ALL`、`--security-opt=no-new-privileges`
- `--security-opt seccomp=xirang-chrome-seccomp.json` 仅用于复现功能 PoC。它的 `defaultAction` 是 `SCMP_ACT_ALLOW`，不得用于生产、不得称为“全硬化”
- `--network` 为 internal bridge，默认无公网出口（R4 受控出口白名单另行开放）
- `--shm-size`（在真实页面/多标签/崩溃恢复场景测量后冻结默认值，见 Browser-1）

Chrome sandbox 完整性以运行时证据为准：全进程 0 个 standalone `--no-sandbox`，
sandboxed renderer 在独立 user+pid namespace。**不得**用 `--no-sandbox` 或 `--privileged` 绕过。

生产 gate 还必须从 Docker 当前默认拒绝式 profile 派生最小规则，并做正向 Chrome 启动与危险 namespace、非预期 syscall、宿主/私网访问的负向测试。通过前，本目录只证明镜像和 CDP 路径可行。
