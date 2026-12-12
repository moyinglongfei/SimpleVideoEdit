# 登录凭据表 `download_credentials`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `provider` | `TEXT PRIMARY KEY NOT NULL` | 网站标识，如 `youtube`。每个网站保存一份登录凭据。 |
| `cookie_ciphertext` | `BLOB NOT NULL` | Cookie 密文。字段要求非空二进制值，写入方负责在入库前加密。 |
| `created_at` | `TEXT NOT NULL` | 首次保存时间，UTC ISO 8601，精确到毫秒。 |
| `updated_at` | `TEXT NOT NULL` | 最近一次更新凭据的时间，格式同上。 |
