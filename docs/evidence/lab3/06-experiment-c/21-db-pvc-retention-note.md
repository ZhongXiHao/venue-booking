# 实验 C2 数据库缩容：PVC 与数据保留确认

执行者：后端同学（2026-12-13）；集群/数据库同学复核。

## 操作

1. `kubectl -n venue-booking scale statefulset/database --replicas=0`（19:55:01）
2. 约 90 秒后 `kubectl -n venue-booking scale statefulset/database --replicas=1`（19:56:31）

证据：`14-db-operations.txt`、`13-db-timeline.txt`、`15-db-after.txt`、`18-db-promql.txt`。

## PVC 与恢复

- StatefulSet 缩容到 0 只删除 Pod，**不删除** PVC `data-database-0`。
- 恢复到 1 副本后，`database-0` 重新挂载同一 PVC；`kube_statefulset_status_replicas_ready` 在 19:56:46 回到 1，API 可用副本在 19:57:01 回到 2。
- 这与 Lab 2 持久化结论一致：删除 Pod / 缩容不会清掉 `volumeClaimTemplates` 创建的卷。业务侧预约数据在恢复后仍可查询；实验遗留的 4 条 ACTIVE 预约已清理（见 `20-sample-times-and-leftovers.txt`）。

## 观测含义

依赖不可用阶段出现 5xx / 客户端超时，可用副本降为 0；数据库就绪后 API 就绪探针通过，流量恢复。结论主要依据 Prometheus / Grafana，kubectl 事件与 API 日志作辅助。
