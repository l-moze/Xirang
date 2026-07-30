# Xirang interactive-browser 沙箱镜像（design P-SANDBOX-3 主线）。
#
# 浏览器场景生产主线：容器内仅 Chrome + 一个 CDP 出口，无桌面 / 无窗口管理器 /
# 无远程桌面服务。Agent 通过 CDP/DOM/扩展做协议级控制；用户观察与接管走
# CDP Page.startScreencast / Input.dispatch*，由 Xirang 前端渲染。
#
# 基础镜像固定到 digest（内容寻址）。网络受限环境可用
# --build-arg BASE_IMAGE=<mirror>/library/ubuntu:24.04@sha256:<同一 digest> 覆盖来源。
ARG BASE_IMAGE=ubuntu:24.04@sha256:4fbb8e6a8395de5a7550b33509421a2bafbc0aab6c06ba2cef9ebffbc7092d90
FROM ${BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive

# Google Chrome 官方 .deb 通过 build-arg 传入（避免构建期依赖外网；已实测
# 官方 .deb 自带 /opt/google/chrome/chrome-sandbox 且 SUID 位正确）。
# Ubuntu 仓库的 chromium-browser 是 snap 过渡包，容器内不可用，故不使用。
ARG CHROME_DEB=google-chrome-stable.deb

# 运行时依赖：字体、CA 证书、Xvfb（可选 headed 模式用，headless=new 不需要）、
# tini 作 PID 1 只做信号转发与僵尸回收。不装桌面 / WM / VNC / nginx / s6。
COPY ${CHROME_DEB} /tmp/chrome.deb
RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends /tmp/chrome.deb \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        fonts-liberation \
        tini \
        xvfb \
    && rm -rf /var/lib/apt/lists/* /tmp/chrome.deb

# 非 root 用户 uid 10001（与其他 profile 一致）。
RUN groupadd -g 10001 xirang \
    && useradd -u 10001 -g 10001 -m -d /config -s /bin/bash xirang \
    && chown -R 10001:10001 /config

# 确认 Chrome sandbox SUID helper 就位（缺失即构建失败，防止回退 --no-sandbox）。
RUN test -u /opt/google/chrome/chrome-sandbox

COPY start-browser.sh /usr/local/bin/start-browser.sh
RUN chmod 0755 /usr/local/bin/start-browser.sh

# 运行用户、只读根、cap_drop=ALL、no-new-privileges、自定义 seccomp、网络与
# 资源限制均由平台在创建容器时强制（见 docs/design-phase2.md P-SANDBOX-3/5），
# 镜像本身不承载这些配置，避免用户镜像侧规避。
USER 10001
ENV HOME=/config
WORKDIR /config
# CDP 端口仅监听 127.0.0.1，不 EXPOSE（不直接暴露容器端口，必须经 CDP Broker 中转）。
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/usr/local/bin/start-browser.sh"]
