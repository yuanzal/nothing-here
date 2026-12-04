# 账号与云端副本

本地：

```powershell
pip install -r server/requirements.txt
python -m server
```

浏览器打开 `http://127.0.0.1:8787/`。数据默认写在 `server/data/cloud.db`。

环境变量：

| 变量 | 含义 |
| --- | --- |
| `NOTHING_HERE_DB` | SQLite 路径 |
| `NOTHING_HERE_HOST` / `NOTHING_HERE_PORT` | 监听地址，默认 127.0.0.1:8787 |
| `NOTHING_HERE_CORS` | 允许的官网来源，逗号分隔；默认 `*` |

GitHub Pages 上的 `site/config.js` 要把 `api` 改成这台机器的地址。
