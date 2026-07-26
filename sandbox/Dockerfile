# Xirang 沙箱镜像（design D8）。
#
# 基础镜像固定到 digest（内容寻址，与 docker.io 官方 manifest 一致）。
# 网络受限环境可用 --build-arg BASE_IMAGE=<mirror>/library/python:3.12-slim-bookworm@sha256:<同一 digest>
# 覆盖拉取来源；digest 不变即视为同一镜像。
ARG BASE_IMAGE=python:3.12-slim-bookworm@sha256:d50fb7611f86d04a3b0471b46d7557818d88983fc3136726336b2a4c657aa30b
FROM ${BASE_IMAGE}

# 预装 D8 承诺的工具集：Bash、coreutils、findutils、grep、sed、git、ripgrep、
# Python 与 pytest。不预装 Node/Go/Java/编译器/浏览器。
RUN apt-get update \
    && apt-get install -y --no-install-recommends findutils git ripgrep \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir pytest

COPY command_runner.py /opt/xirang/command_runner.py
RUN chmod 0755 /opt/xirang/command_runner.py

# 运行用户、只读根、网络、资源限制均由平台在创建容器时强制（D8），
# 镜像本身不承载这些配置，避免用户镜像侧规避。
WORKDIR /workspace
