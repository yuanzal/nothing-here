# 官网与云端副本

Nothing Here 的公开站点与账号服务。桌面托盘可登录、每 5 分钟推送、退出再推一次，并提供云同步。失败不影响本机。术语以 [`GLOSSARY.md`](GLOSSARY.md) 为准。

## 放哪

同一远端仓库 `yuanzal/nothing-here`：

- `site/` 官网静态页。GitHub Pages 只发这一目录。
- `server/` Python HTTP 服务 + SQLite。另机部署。本地可用同一进程带上 `site/` 方便调试。

许可证 MIT，与桌面应用相同。密钥和用户数据不进 git。

## 官网

瑞士国际主义：Helvetica 族无衬线、网格、黑白、强调色 `#1C1C1C`（托盘 N 标）、中文、少装饰。

| 页 | 未登录 | 已登录 |
| --- | --- | --- |
| 首页 | 介绍、下载、去登录/注册 | 介绍、下载、去账号 |
| 注册 | 邮箱 + 密码 | 转到账号页 |
| 登录 | 邮箱 + 密码 | 转到账号页 |
| 账号 | 转到登录 | 邮箱、下载、退出；显示是否已有云端副本（不渲染书正文、不改进度） |

下载指向 GitHub Release 最新 Windows zip。站点默认地址 `https://yuanzal.github.io/nothing-here/`。接口根地址写在 `site/config.js`，可改。

## 接口

`server/`：注册、登录、当前账号、读写云端副本。邮箱 + 密码，不验证邮箱、不找回密码。令牌放 `Authorization: Bearer`，方便以后桌面应用和 Pages 跨域共用。

云端副本 JSON 版本 `1`。上限：单本正文 20MB、每账号 50 本。只有该账号能读写。

协议（托盘后接）：已登录每 5 分钟推送一次，退出再推一次。失败不影响本机。日常读写仍是本机库。

## 自托管

```text
pip install -r server/requirements.txt
python -m server
```

默认 `http://127.0.0.1:8787`，同时提供 API 与 `site/`。数据文件默认 `server/data/cloud.db`。
