# 云端 Codex 用量同步

火山云上的 `zyx-profile-sync.timer` 每天北京时间 09:30 启动一次服务。服务从官方 Codex CLI 读取账号用量，在临时主干副本运行 `scripts/publish_activity.sh codex`。每次刷新也会根据两个平台的逐日数据重算主页总览，有变化时一起提交。系统错过一次定时后会在下次启动时补跑。

## 恢复部署

1. 准备带有 Git、Python 3.9+、OpenSSH、systemd 和支持 `account/usage/read` 的官方 Codex CLI 的 Linux 主机。创建系统用户 `zyx-profile-sync`，家目录设为 `/var/lib/zyx-profile-sync`，权限设为 0700。
2. 以该用户运行 `codex login`，通过 OpenAI 官方页面登录主页所用的 ChatGPT 账号。无桌面服务器可以使用官方设备授权或 SSH 回环端口转发。
3. 以该用户生成 ED25519 密钥 `~/.ssh/github-profile`，将公钥作为仅此仓库可写的 GitHub deploy key 登记。将经过 GitHub 官方核对的主机公钥写入该用户的 `~/.ssh/known_hosts`。
4. 从本目录安装并验收服务。

```sh
sudo install -D -m 0755 zyx-profile-sync /usr/local/libexec/zyx-profile-sync
sudo install -m 0644 zyx-profile-sync.service zyx-profile-sync.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start zyx-profile-sync.service
sudo journalctl -u zyx-profile-sync.service -n 20 --no-pager
sudo systemctl enable --now zyx-profile-sync.timer
sudo systemctl list-timers zyx-profile-sync.timer
```

首次登录后应核对云端返回的历史逐日用量与仓库已发布的账号记录。日常运行结果写入该服务的 journal。遇到授权失效时，以同一系统用户重新进行官方登录，再手动启动服务验收。
