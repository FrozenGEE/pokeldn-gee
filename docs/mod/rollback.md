---
title: 回滚点
nav_order: 92
---
# 回滚点（本地 git tag）

每次要存档时在这里记一笔：tag 指向当时的提交，标签只在本地，没有推到远端。

| tag | 日期 | 提交 | 内容 |
|---|---|---|---|
| `backup/pre-min-size-2026-11-14` | 2026-11-14 | `1bb66e0d` | 加 Min/Max 按钮和体型字段之前的状态 |
| `backup/post-ui-webdav-2026-11-14` | 2026-11-14 | `24488f96` | UI 尺寸统一、选项表单 3+2 排布、内置繁体包、导航栏锁定页、WebDAV 地址/账号失焦保存（密码仍只在本次运行保留） |

## 查看与恢复

```bash
git tag -l "backup/*"                     # 列出所有存档
git show --stat backup/post-ui-webdav-2026-11-14
git checkout backup/post-ui-webdav-2026-11-14   # 只看/试跑当时的代码（detached）
git switch gee                                  # 回到最新开发分支
```

真要退回去：

```bash
git switch -c restore-<tag> backup/<tag>   # 从存档拉一个分支出来，比直接 reset 安全
```

## 相关

- 功能说明见 [README.md](README.md)。
- 语言包、WebDAV、导航栏的实现细节见各模块文件头注释。
