# Desktop-0 Webtop 准入实验（2026-07-28）

状态：**功能/性能实验、官方运行契约复核、显式任务卷和 Wayland 补测均已完成（共 2 轮）；2026-07-28 当日新 digest（Ubuntu 26.04 + Chromium 150）独立复验（第 3 轮）已完成。结论维持：Webtop 通过功能/性能基线，未通过生产安全兼容 gate；6 项 Xirang 安全不变量硬性失败，新 digest 未修复任何已知失败项。**

本报告是 `docs/design-phase2.md` P-SANDBOX-3/5 的运行证据，不改变 Active MVP 的 `spec.md`/`docs/design.md` 契约，也不表示 Desktop 已实现或可用。

## 1. 实验问题

1. 固定 Webtop `ubuntu-xfce` 是否能在当前主机上稳定启动 XFCE/Selkies，并被限制为无公网出口？
2. 官方 `HARDEN_DESKTOP` 等配置是否真正关闭 sudo、文件传输、剪贴板、共享和控制通道？
3. Webtop 能否直接满足 Xirang 当前 `SandboxBackend` 的 UID 10001、只读根、`cap_drop=ALL`、`no-new-privileges` 和默认断网边界？
4. 限制虚拟显示分辨率是否能低成本降低 Desktop 空闲资源？
5. 加载一个可见 Chromium 空白页后的内存/PIDs 是否适合复用 MVP 的 512 MiB/128 PIDs 默认值？

## 2. 固定输入与环境

| 项目 | 值 |
| --- | --- |
| Docker Server | 29.6.2, linux/amd64 |
| Docker Desktop 内存上限 | 7.755 GiB |
| 实验前外部运行容器 | 17 |
| 实验前外部容器内存快照 | 约 4.2 GiB |
| 主机可用 C 盘空间 | 约 23.6 GB |
| OCI index | `sha256:95a9c44f7cceda08af50cff5407663263b855778ee838e26a954efc199648735` |
| amd64 manifest / image ID | `sha256:4a1afe9e257045c587d118427770e71c69148608aae15764af19b05f2ae0138a` |
| amd64 config | `sha256:d24315bce1a175f1c3134e7b46e6b939a41e7b2ca00da2d1705918cc0b67c369` |
| 18 个压缩层合计 | 1,163,066,970 bytes（约 1.083 GiB） |
| 容器实验上限 | 1 CPU、1 GiB memory/swap、256 PIDs、256 MiB `/dev/shm` |
| 补测时当前 OCI index | `sha256:6a62904004f685b3a3eaeecfe022939c9349628c728f698f792ed4670009f8c6` |
| 补测 amd64 manifest / image ID | `sha256:70b923d988f0f5a2e55a29706222ae5dcf6c9d9d78b2cc37d277d8612397d008` |
| 补测 arm64 manifest（未运行） | `sha256:7a0d95933fd6affa4fad6a423171469255a56247eb24e0a443b59583fca21a4a` |
| 补测 revision / 创建时间 | `071a4128260bcbf588d1b55d7a19003047aba09a` / `2026-07-28T05:02:06Z` |
| 补测 18 个压缩层合计 | 1,192,706,927 bytes（约 1.111 GiB） |
| 补测容器上限 | 1 CPU、2 GiB memory/swap、512 PIDs、1 GiB `/dev/shm` |

实验容器和网络使用 label `xirang.experiment=desktop0`；没有停止或修改用户现有容器。功能轨使用 Docker internal network，并以容器内 HTTPS 探针验证 readiness。

### 2.1 官方运行契约复核

本轮按用户指定的 [LinuxServer Webtop Volume Mappings](https://docs.linuxserver.io/images/docker-webtop/#volume-mappings-v) 继续核验了官方页面、官方 README 与固定镜像，采用的文档源码为 `linuxserver/docker-webtop@3303cbfde7cc2d85cff9695c87455ff448417fd6`。官方文档与本实验相关的约束是：

- `/config` 是 **`abc` 用户的完整 home directory**，不是只含少量程序配置的目录；浏览器 profile、cookie、下载、应用设置和用户文件都会进入这个状态面。
- `PUID`/`PGID` 用于协调挂载卷权限；官方要求宿主目录 owner 与指定 UID/GID 对齐。Xirang 不能因此开放任意宿主 bind mount，只能使用平台创建、登记和回收的任务级 managed volume。
- 官方 Compose/CLI 示例实际使用 `shm_size: "1gb"` / `--shm-size="1gb"`，参数表也建议所有桌面镜像设置共享内存。初始实验使用 256 MiB，补测使用 1 GiB；两者都只是已测点，不能作为生产推荐值。
- 官方要求 HTTP 3000 经代理，完整功能使用 HTTPS；默认无认证，`CUSTOM_USER`/`PASSWORD` Basic Auth 只适合可信本地网络，公网暴露应经过强认证反向代理。Xirang 因此不能直接发布 3000/3001。
- 官方明确 GUI terminal 默认可免密 `sudo`，并警告 `seccomp=unconfined` 会削弱 Docker 的关键隔离层。`HARDEN_DESKTOP` 只是纵深配置，不能替代 Xirang 的容器和代理边界。

此前功能实验没有显式指定 `/config`，但固定镜像 OCI config 声明了 `VOLUME /config`，Docker 会自动创建匿名卷。这解释了容器能够启动以及删除容器后卷总数恢复；它**不等于**已经验证了任务卷 identity、同任务重启复用、跨任务隔离和终态回收。

官方当前文档还暴露出两项必须单独处理的漂移：

1. 文档声明 `SELKIES_FILE_TRANSFERS` 设为 `""` 或 `none` 可禁用传输。旧、新两个固定 digest 都把显式 `none` 判为无效；新 digest 在仅启用 `HARDEN_DESKTOP` 时虽写入 0-byte 环境值，Selkies 最终仍回退为 `['upload','download']`。同时，hardening 会删除 nginx `/files` 下载路由，实测 `/files/` 返回 404。结论是**下载路由已关闭，但 Selkies 后端传输能力未关闭**，生产 gate 仍失败。
2. 文档笼统声明桌面容器已默认转向 Wayland，但 `ubuntu-xfce` 当前分支、精确 `ubunturesolute` 基座和新 OCI config 均未默认设置 `PIXELFLUX_WAYLAND=true`；不显式设置时实际使用 X11。显式 `true` 时新 digest 可正常启动 Labwc/Xwayland。Xirang 必须把显示栈作为 profile 参数并验证实际进程，不能依赖通用文档描述。

## 3. 实验轨与结果

### 3.1 冷拉取

固定 amd64 digest 首次 `docker pull` 用时 **589.8 秒**并成功完成。该结果受本机网络和磁盘影响，不能外推为生产 SLO，但足以否定“任务到达后再临时拉取约 1.1 GiB 镜像”的默认路径。

**结论**：Desktop 节点必须预拉取固定 digest；冷拉取与容器冷启动分别计量，不得合并平均。

### 3.2 功能硬化轨（上游可写根）

主要参数：

```text
PUID=10001
PGID=10001
HARDEN_DESKTOP=true
START_DOCKER=false
network=<internal bridge>
security-opt=no-new-privileges
```

结果：

- 容器 `StartedAt` 到 Selkies `All main components initialized` 约 **4.30 秒**。
- 容器内 `https://127.0.0.1:3001/` 返回 HTTP 200，单次探针约 4.2 ms。
- `abc` 映射到 UID/GID 10001；调用 `/usr/bin/sudo` 返回 `permission denied`。
- `START_DOCKER=false` 后不存在 `/var/run/docker.sock`，但镜像内 Docker Engine/CLI 与 root supervisor 仍存在。
- internal network 下访问 `https://example.com` 失败于 DNS 解析，公网出口被阻断。
- Xvfb 默认启动为 **15360×8640**，空闲资源约 **875.1 MiB、1.01% CPU、115 PIDs**。
- 未启动 Chromium 时已有多项 root 常驻 supervisor/nginx/cron/watchdog 进程；任务进程不是“全容器无 root”。

### 3.3 官方 hardening 的负向证据

以下结果均来自固定镜像的实际日志/进程，不是文档推断：

1. 显式 `SELKIES_FILE_TRANSFERS=none` 被判为无效并回退到系统默认；不显式设置而只启用 `HARDEN_DESKTOP` 时，运行配置仍显示 `file_transfers=['upload','download']`。UI 中隐藏 Files 不等于传输能力已关闭。
2. `SELKIES_GAMEPAD_ENABLED=false` 时仍初始化四个 gamepad interposer；配置降低可用能力，但没有降低进程/代码攻击面。
3. 未设置 `SELKIES_MASTER_TOKEN` 时进入 `Legacy Mode`；设置后虽然进入 `Secure Mode`，启动日志会把 `master_token` 值写入完整 settings。真实令牌不得按该路径注入，必须先修复日志脱敏或由 Xirang 代理完全隔离该控制面。
4. `HARDEN_DESKTOP` 确实禁用了 sudo 可执行权限和 GUI terminals，这是有效的纵深配置，但不能替代容器隔离。

### 3.4 Chromium sandbox

镜像内 `/usr/bin/chromium` 与 `/usr/local/bin/wrapped-chromium` 在 PID 1 检测到 Docker seccomp 后都会追加：

```text
--no-sandbox --test-type
```

直接绕过 wrapper 启动 `/usr/bin/chromium-browser`（不带 `--no-sandbox`）立即失败：

```text
No usable sandbox!
```

镜像中 `chromium-sandbox` 的 dpkg 状态为 `unknown ok not-installed`。因此 Webtop 原样 Chromium 不满足 Xirang 的浏览器 sandbox 不变量。任何派生方案都必须安装/验证可用 sandbox、移除上游 wrapper 的自动降级，并对实际 Chromium 子进程参数做断言。

### 3.5 Xirang 当前隔离兼容轨

| 变体 | 结果 | 证据 |
| --- | --- | --- |
| `user=10001:10001` + 只读根 + drop all + NNP | **失败**，约 115 ms 退出 100 | s6 要求 `/run` 属于 root，当前身份无权修复 |
| root PID 1 + 只读根 + `/run` 普通 tmpfs | **失败**，退出 126 | s6 `/run/s6/basedir/bin/init: Permission denied` |
| root PID 1 + 只读根 + `/run:exec,suid` | s6 继续启动，但 Desktop **不可用** | 只读模式忽略 PUID/PGID，实际 UID 回退 911/1001；nginx/Selkies 初始化写 `/etc`、`/usr/share` 失败 |

**结论**：Webtop 不能直接复用当前 `_container_options()`。使它启动需要 root/s6 bootstrap、允许 suid 的 `/run` 以及多处启动期写入；这不是增加几个 tmpfs 就能安全解决的兼容问题。

### 3.6 分辨率优化轨

将 Xvfb 上限从默认 15360×8640 限制为 1920×1080，并锁定会话为 1280×800、30 FPS：

```text
MAX_RES=1920x1080
SELKIES_MANUAL_WIDTH=1280
SELKIES_MANUAL_HEIGHT=800
SELKIES_FRAMERATE=30
```

| 状态 | Memory | CPU | PIDs |
| --- | ---: | ---: | ---: |
| 默认 16K 虚拟屏、未启动 Chromium | 875.1 MiB | 1.01% | 115 |
| 1920×1080 上限、未启动 Chromium | 228.5 MiB | 0.80% | 115 |
| 1920×1080 上限、Chromium `about:blank` | 637.7 MiB | 0.74% | 229 |

限制分辨率使空闲内存降低约 **74%**，是本轮明确的低成本高收益优化。但仅空白页已使用 229 PIDs，接近 256 上限；MVP 的 512 MiB/128 PIDs 不可复用到 Desktop profile。真实网页、多标签、下载与录制场景仍需 1/1.5/2 GiB、384/512 PIDs 的容量矩阵，不在本轮凭空确定生产默认值。

### 3.7 官方契约驱动的补测

当前 tag 已更新为上表新 digest。即使旧镜像仍在本机缓存，本次更新拉取仍耗时 **617.4 秒**，且只有 2 层命中缓存；这再次否定任务关键路径拉取。

补测资源统一使用 label `xirang.experiment=desktop0-volume-v2`，无宿主目录 bind mount、无真实 cookie/token/`.env`，结果如下：

| 项目 | 结果 | 证据含义 |
| --- | --- | --- |
| 显式 managed volume | `/config` mount 类型为 `volume`，名称与任务资源账本一致；owner `10001:10001` | PUID/PGID 可用于平台受管卷，但不证明容器全程非 root |
| 同任务重启 | 删除首个容器、保留同一卷后重启，marker 与 `/config/ssl/cert.key` 均保留 | 同一任务恢复语义成立；`/config` 确实包含敏感私钥，禁止整体导出 |
| 跨任务隔离 | 第二任务使用不同卷，读取第一任务 marker 返回不存在 | 独立 volume identity 可隔离 home/profile 状态 |
| 显式 `none` | 环境文件为 `none`，Selkies 警告 invalid 并回退 `['upload','download']` | 官方文档与 parser 不一致 |
| HARDEN 自动空值 | 环境文件为 0 byte，Selkies 仍回退 `['upload','download']` | UI 隐藏/空环境值不等于后端 enforcement |
| 下载路由 | 两种 hardening 组合均无 nginx `/files` location，HTTPS `/files/` 为 404 | 下载 HTTP 路由关闭；上传/控制通道仍不能据此判安全 |
| 默认显示栈 | 新 OCI config 无 Wayland 默认值；显式 `PIXELFLUX_WAYLAND=false` 启动 Xvfb | `ubuntu-xfce` 实际默认路径是 X11 |
| 显式 Wayland | `PIXELFLUX_WAYLAND=true` 后 1.46s 到 Selkies ready；实际进程含 Labwc、XFCE、Xwayland | Wayland 功能 PoC 通过，不等于 GPU/真实页面性能通过 |
| X11 资源（无 Chrome） | 稳定快照约 541.7 MiB、0.87% CPU、125 PIDs | 新 digest/1 GiB shm 下与旧 digest 差异显著，旧资源结论不可继承 |
| Wayland 资源（无 Chrome） | 稳定快照约 197.5 MiB、1.13% CPU、99 PIDs | 当前主机上明显更轻，但仍需重复样本和真实 Chrome 容量矩阵 |
| Docker socket | 两个补测容器均不存在 `/var/run/docker.sock` | `START_DOCKER=false` 有效；镜像内 Docker 组件仍存在 |
| Chromium wrapper | 新 digest 两个 wrapper 仍包含 `--no-sandbox --test-type` | 当前 digest 继续不通过浏览器 sandbox gate |
| 终态清理 | 删除 2 容器、2 卷、1 internal network 用时 1.87s；label 查询全为 0 | 本轮显式任务卷清理通过 |

本轮只验证了 1 GiB shm + 2 GiB memory 的空闲 Desktop，没有启动真实 Chrome 页面；256/512/1024 MiB shm × 1/1.5/2 GiB memory × 真实页面/多标签/崩溃恢复仍是下一阶段容量矩阵，不能据此冻结默认值。

## 4. Gate 判定

| Gate | 判定 | 说明 |
| --- | --- | --- |
| 固定 digest / 多架构 | 通过 | 旧/新 index、amd64、arm64 digest 与 revision 已记录；arm64 未运行 |
| 冷拉取成本 | 有证据，未通过按任务拉取 | 首次 589.8s；更新拉取 617.4s；必须预拉取 |
| Desktop/HTTPS readiness | 通过功能基线 | 约 4.30s 到 ready，HTTP 200 |
| 默认无公网出口 | 通过实验 | internal network DNS/公网不可达 |
| sudo/DinD 配置硬化 | 部分通过 | sudo 不可执行、无 daemon socket；组件仍在镜像/root supervisor 中 |
| 文件传输关闭 | **失败** | 新 digest 中显式 `none` 和 HARDEN 空值均回退 upload/download；nginx 下载路由虽为 404，Selkies 后端仍未关闭 |
| 控制令牌保密 | **失败** | master token 出现在启动日志 |
| Chrome sandbox | **失败** | wrapper 强制 `--no-sandbox`；原生 sandbox 不可用 |
| Xirang UID/只读根/capability 兼容 | **失败** | s6、`/run` suid、启动写入与 PUID 语义冲突 |
| 资源适配 | **失败现有默认，发现优化方向** | 新 digest 空闲 Wayland 197.5 MiB/99 PIDs，X11 541.7 MiB/125 PIDs；真实 Chrome/shm 容量矩阵仍缺 |
| 显式任务卷 | 通过实验 | 同任务恢复、跨任务隔离、UID/GID 与终态删除均通过；尚未接入平台资源账本 |
| 清理 | 通过实验 | 两轮 label 下均 0 残留；补测清理 1.87s |

## 5. 工程裁定与下一步

> **后续演进（非本实验当日结论，供追溯）**：本节第 2、3 条为 2026-07-28 当日的下一步判断。后续产品方向已收敛为 `interactive-browser`（Chrome + CDP，无桌面）主线与 `interactive-desktop`（KasmVNC + openbox）候选兼容 profile；但最终文档审计发现仓库中没有后者所谓“8/8 已通过”的可复现实验材料，因此该结论已撤回为待验证。当前权威见 `docs/spec-phase2.md` §7.2、`docs/design-phase2.md` P-SANDBOX-3 与证据矩阵。以下原文保留为 Webtop 当日记录。

1. Webtop `ubuntu-xfce` 继续作为 Desktop-0 **功能、交互和性能对照基线**，不进入生产镜像直接依赖。
2. 生产主线改为 Xirang 自维护最小 Desktop 镜像；从 Webtop 提取可验证的 Selkies/分辨率/配置经验，而不是继承完整 s6/DinD/sudo/XFCE 制品。
3. 显示传输下一轮比较最小 noVNC 与经修补的 Selkies：前者优先简单与攻击面，后者必须先修复文件传输 enforcement、token 日志和非必要服务。
4. 浏览器必须使用可验证的非 root sandbox；进程参数中出现 `--no-sandbox` 即 gate 失败。
5. Desktop profile 使用独立资源配置和节点预拉取策略；`MAX_RES=1920x1080`、1280×800/30 FPS 作为下一轮实验起点，不直接晋级为产品默认值。
6. 下一轮原型应覆盖真实页面、多标签、Agent/用户同一 profile、显示重连、控制权 epoch、浏览器崩溃和任务取消；每项都要再次验证零残留与凭据不落日志。
7. `/config` 按完整 home/profile 管理：仅同一任务恢复时复用，跨任务禁止复用，任务终态必须删除；报告、下载等产品产物使用独立导出路径。
8. Webtop 的上游文档、分支 HEAD、浮动 tag 和固定运行 digest 是四类不同证据。后续准入必须同时记录它们，任何一项更新都不得继承旧 digest 的安全或性能结论。

## 6. 第 3 轮独立复验（新 digest，2026-07-28 当日构建）

与上一轮使用不同的 digest（当日拉取的浮动 `ubuntu-xfce` tag → 本地 image ID `sha256:6a629040...`），以不继承旧结论的方式独立重测 10 项安全不变量。

### 6.1 新 digest 固定坐标

| 项目 | 值 |
| --- | --- |
| 本地 image ID | `sha256:6a62904004f685b3a3eaeecfe022939c9349628c728f698f792ed4670009f8c6` |
| amd64 manifest | `sha256:70b923d988f0f5a2e55a29706222ae5dcf6c9d9d78b2cc37d277d8612397d008` |
| config digest | `sha256:cd2ba0b89c631abc8a31191a7e0bd0d39e460d39368bf8d8991472810afab7a` |
| 构建时间 | `2026-07-28T05:02:06Z` |
| 基础 OS | Ubuntu 26.04 |
| Chromium | `150.0.7871.181` |
| 压缩大小 | ~1.16 GiB / 解压 ~4.53 GiB |

### 6.2 独立复验 Gate 判定表

| Gate | 判定 | 证据 |
|------|------|------|
| 冷拉取成本 | inconclusive | 实测 5.5s（宿主已有共享层），非真冷拉取；真实冷拉按 ~1.16 GiB 网络传输估算 |
| Desktop readiness | pass | HTTPS 127.0.0.1:3001 探针 HTTP 200，elapsed 235ms |
| 默认无网络 | pass | `internal=true`；容器内 curl 公网全部拒连或 DNS 解析失败 |
| 非 root 运行 | **fail** | 硬化模式 PID 1 s6-svscan、nginx master、全部 s6-supervise 及多个 bash 均为 UID 0；仅桌面/显示进程为 abc(10001) |
| 只读根兼容 | **fail** | init-nginx 无法写 `/etc/nginx/sites-available/`、`/usr/share/selkies/web/`、`/config/ssl/`；nginx 不启动，desktop 永不就绪；**镜像自身日志打印"read-only + non-root 不受支持"** |
| cap_drop=ALL | **fail** | 即使 root + 可写根，s6 init chown `/config` 仍 `Operation not permitted`；`s6-applyuidgid: unable to set supplementary group list`（缺 CAP_CHOWN/SETGID/SETUID），无显示进程启动 |
| sudo 禁用 | pass | `HARDEN_DESKTOP=true` 下 sudo exec 返回 Permission denied |
| 无 Docker socket | pass | `/var/run/docker.sock` 与 `/run/docker.sock` 均不存在 |
| 文件传输关闭 | **fail** | `SELKIES_FILE_TRANSFERS=none` 正确传入（env + container_environment 均为 none），但 Selkies 运行时解析为 `'file_transfers': ['upload','download']`（默认回退）；UI 仅隐藏了侧栏按钮（`ui_sidebar_show_files: False`），后端 ws:8082 仍允许双向传输 |
| 令牌不落日志 | **fail** | 哨兵值 `SELKIES_MASTER_TOKEN=XIRANG-SENTINEL-TOKEN-9f3a2b7c` 在 `docker logs` 启动设置转储中原文出现（`'master_token': 'XIRANG-SENTINEL-TOKEN-9f3a2b7c'`） |
| Chrome sandbox | **fail** | 默认 seccomp 下 `unshare --user --pid` exit 1；wrapper 自动注入 `--no-sandbox --test-type`；实际 browser/zygote/gpu/renderer 进程全部带 `--no-sandbox`；`chrome-sandbox` SUID helper 缺失，abc 用户 `unshare --user` 返回 Operation not permitted——无任何可用 sandbox 机制 |
| 资源适配 | **fail** | 空闲桌面 133–145 PIDs（超 MVP 128 上限），内存 230–697 MiB；Chromium 空白页升至 233 PIDs / ~360–900 MiB；PID 单项即破预算 |
| 显式任务卷 | pass | named volume 挂 `/config`，marker 持久化复用通过，跨任务隔离通过 |
| 清理 0 残留 | pass | label 查询 0 容器、0 卷、0 网络 |

### 6.3 第 3 轮工程裁定

**结论与第 1–2 轮完全一致，且更确定。** 新 digest（当天构建，Ubuntu 26.04 + Chromium 150.0.7871.181）10 个安全不变量中 **6 个硬性失败，上一轮所有失败项无一被修复**：

1. **非 root / 只读根 / cap_drop=ALL 与 s6-overlay 是架构冲突，不是配置问题**。s6 preinit 必须 root 来修 `/run` 属主、chown `/config`、设 supplementary group；剥夺任一权限桌面直接起不来。三选一都无法在保持功能的前提下满足。镜像自身已明确打印"read-only + non-root 不受支持"——这是上游设计声明，不是 bug。
2. **文件传输关闭是 Selkies 后端的假执行**。`none` 被静默丢弃回退默认双向。UI 按钮隐藏属"障眼法"——隐藏不等于关闭。Xirang 必须用自己的代理层或 fork Selkies 来真正阻断传输端点。
3. **令牌明文落日志**。这是安全不变量中最不可妥协的一项。master token 进启动日志和世界可读环境文件，任何能看到容器输出的人都能获取令牌。
4. **Chrome sandbox 与 Docker 默认 seccomp 互斥**。wrapper 强制 `--no-sandbox`，镜像没打包 SUID sandbox helper。要恢复真 sandbox 必须放开 seccomp/userns，与不变量 3、4 直接对立——不能两全。
5. **资源超标是硬数据**。空闲即超 128-PID 预算，MVP 512 MiB 档位不现实。

**Xirang interactive-desktop 生产镜像必须走自建路线**：非 s6 init、直接以 uid 10001 起进程、可写层限定在显式 volume、Chromium sandbox 与 seccomp 策略单独设计。Webtop 的实验价值在于**编排层模式**——网络隔离、卷编排、sudo 禁用——这些可以在 Xirang 自有沙箱中直接复用，无需依赖 Webtop 镜像本体。
