#!/bin/bash
# Xirang interactive-browser 启动脚本（design P-SANDBOX-3 主线）。
#
# 默认 --headless=new：真 Chrome，支持扩展，最轻（连 X server 都不需要）。
# CDP 端口仅监听 127.0.0.1；不直接暴露容器端口，由控制面 CDP Broker 中转。
# 需要整屏捕获或反 headless 指纹时，平台可将 XIRANG_BROWSER_MODE 设为 xvfb
# 走 Xvfb + headed 模式（扩展兼容性最好，见 Browser-1 待定项）。
set -euo pipefail

export HOME=/config

# CDP 端口与地址：默认只监听 loopback。Broker 从容器网络侧连入。
CDP_PORT="${XIRANG_CDP_PORT:-9222}"
CDP_ADDR="${XIRANG_CDP_ADDR:-127.0.0.1}"
PROFILE_DIR="${XIRANG_PROFILE_DIR:-/config/profile}"
mkdir -p "$PROFILE_DIR"

# 通用 Chrome 参数：关闭首启噪音、后台联网与组件更新（默认无网络，避免噪音日志）。
# 不含 --no-sandbox：sandbox 由 SUID helper + 平台自定义 seccomp 恢复。
COMMON_FLAGS=(
    "--remote-debugging-address=${CDP_ADDR}"
    "--remote-debugging-port=${CDP_PORT}"
    "--user-data-dir=${PROFILE_DIR}"
    "--no-first-run"
    "--no-default-browser-check"
    "--disable-sync"
    "--disable-background-networking"
    "--disable-component-update"
    "--disable-features=Translate"
)

MODE="${XIRANG_BROWSER_MODE:-headless}"
case "$MODE" in
    headless)
        exec google-chrome --headless=new "${COMMON_FLAGS[@]}" about:blank
        ;;
    xvfb)
        # Xvfb 只提供虚拟 framebuffer，不含 WM/桌面。整屏捕获仍由平台侧决定。
        export DISPLAY="${DISPLAY:-:1}"
        Xvfb "$DISPLAY" -screen 0 "${XIRANG_SCREEN:-1920x1080x24}" -nolisten tcp &
        for _ in $(seq 1 40); do
            [ -S "/tmp/.X11-unix/X${DISPLAY#:}" ] && break
            sleep 0.25
        done
        exec google-chrome "${COMMON_FLAGS[@]}" about:blank
        ;;
    *)
        echo "unknown XIRANG_BROWSER_MODE=$MODE (expected: headless|xvfb)" >&2
        exit 2
        ;;
esac
