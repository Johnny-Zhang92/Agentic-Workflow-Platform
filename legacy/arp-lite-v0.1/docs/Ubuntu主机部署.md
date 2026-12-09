# Ubuntu 主机部署（方式 A：本机 Docker）

目标：在 `zhanglihua-MS-7E13`（192.168.1.115 / Tailscale `lab-ubuntu`）上用 Docker 跑完整平台，
不依赖 enine 的 sudo 权限。

## 1. 现状

| 项 | 值 |
|---|---|
| 主机 | Ubuntu 24.04.2 / 内核 6.14 / 16 vCPU / 31 GB / 326 GB 可用 |
| 用户 | `zhanglihua`（在 `docker` 组，可用 Docker 29.1.5） |
| 代码 | `~/project/arp-lite` |
| 镜像 | `arp-lite:0.1.0`（219 MB） |
| 镜像归档 | `~/project/arp-lite/arp-lite-0.1.0.tar`（51 MB，可搬到 enine） |
| 数据 | `~/project/arp-lite/data`（含真实案例 case4：10 次执行、79 个产物） |
| 控制台容器 | `arp-console`，只发布到 `127.0.0.1:8000` |
| 登录方式 | Windows 上 `ssh lab`（Tailscale）；注意 `ubuntu_info.txt` 说密码登录已禁用，用密钥 |

## 2. 构建与运行

```bash
ssh lab
cd ~/project/arp-lite

# 构建（首次约 1 分钟，之后走缓存）
docker build -t arp-lite:0.1.0 .

# 自检（含真实模型）
docker run --rm --env-file .env -v "$PWD/data:/app/data" arp-lite:0.1.0 doctor --with-model

# 跑一次 mock 闭环
docker run --rm --env-file .env -v "$PWD/data:/app/data" arp-lite:0.1.0 \
  pipeline --project-id demo1 --mock-modules IDEA,RESEARCH,WRITING,REVIEW

# 跑真实模型（整条闭环，约 20 分钟）
docker run --rm --env-file .env -v "$PWD/data:/app/data" arp-lite:0.1.0 \
  pipeline --project-id real1 \
  --idea "用 Double Q-learning 降低 bandit 上的过估计偏差" \
  --background "8 动作，噪声档 0.5/2.0，种子 0/1/2"

# 生成单文件报告
docker run --rm --env-file .env -v "$PWD/data:/app/data" arp-lite:0.1.0 \
  report --project-id real1 --out /app/data/reports/real1.html
```

## 3. 只读 Web 控制台（容器常驻）

```bash
# 启动（端口只绑到主机 127.0.0.1）
docker rm -f arp-console 2>/dev/null
docker run -d --name arp-console --restart unless-stopped \
  -p 127.0.0.1:8000:8000 --env-file .env \
  -v "$PWD/data:/app/data" \
  arp-lite:0.1.0 serve --host 0.0.0.0 --port 8000

docker ps --filter name=arp-console
curl -s http://127.0.0.1:8000/healthz
```

在 Windows 上建隧道后访问：

```bash
ssh -L 8000:127.0.0.1:8000 lab
# 浏览器打开 http://127.0.0.1:8000
```

管理：

```bash
docker logs -f arp-console      # 看日志
docker restart arp-console      # 重启
docker rm -f arp-console        # 停止并删除
```

## 4. 镜像搬去 enine（等 enine 有 docker 权限后）

```bash
# Ubuntu 上（已导出）
ls -lh ~/project/arp-lite/arp-lite-0.1.0.tar
scp ~/project/arp-lite/arp-lite-0.1.0.tar grf:/tmp/

# enine 上
docker load -i /tmp/arp-lite-0.1.0.tar
docker run --rm --env-file .env -v "$PWD/data:/app/data" arp-lite:0.1.0 doctor
```

两台机器都是 amd64，镜像可直接互用；**但 enine 上 load/run 仍需要 docker 组权限或 sudo**。

## 5. 已验证（2026-12-09）

- `doctor --with-model`：12 项全绿，模型返回“可用”；
- 容器内读取 `case4`：COMPLETED、10 runs、6 tasks；
- 容器内 mock 闭环：7 个阶段，completed；
- 容器内真实模型闭环（IDEA 用真实模型，其余 mock）：completed，含一次 major revision 回退；
- 容器内 55 个测试全部通过；
- 控制台容器：`/healthz` 正常，项目页 200。

## 6. 注意事项

- `.env` 含模型密钥，权限 600，不要提交到 Git；
- 不要修改 SSH / Tailscale / 防火墙 / 休眠配置，不做 `apt upgrade`，不动 `~/anaconda3` 里的环境（按主机约定）；
- 容器只挂载 `data/`，代码在镜像里；改代码后需要重新 `docker build`；
- 若以后要多用户访问，控制台需要加认证和反向代理，且要先解决“单写者”问题（见 `docs/可视化控制台.md`）。
