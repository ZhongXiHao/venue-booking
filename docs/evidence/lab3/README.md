# Lab 3 验证证据

填写约定沿用 [Lab 2 证据说明](../README.md)：命令输出保存原文，不保存任何密码。

| 子目录 | 内容 | 环境 | 状态 |
|---|---|---|---|
| `00-env/` | 集群、节点、资源、Lab 2 功能回归 | 集群同学的电脑，2026-12-10 | ✅ |
| `01-install/` | `kube-prometheus-stack` 安装结果与 values | 同上 | ✅ |
| `02-verify/` | Prometheus Targets 截图、可用指标清单 | 同上 | ✅ |
| `03-api-metrics/` | API 指标接入、抓取目标、负载预演，同时验证安装步骤可复现 | 后端同学的电脑，2026-12-12 | ✅ |
| [Dashboard 配置](../../../observability/dashboards/README.md) | 6 类、28 个面板及 45 条查询 | 离线检查 | 待目标集群验证 |
| 实验 A、B、C | 参照根 README 第 6.9 节正式执行 | 本组集群 | ⬜ |

[HANDOFF-monitoring-ready.md](HANDOFF-monitoring-ready.md) 是 2026-12-10 监控组件装好时的交接说明，当时 API 还没接入。API 的 ServiceMonitor 以 [k8s/monitoring/servicemonitor.yaml](../../../k8s/monitoring/servicemonitor.yaml) 为准。

## 03 API 指标接入

在另一台电脑的 `k8s-lab`（3 节点，Kubernetes v1.37.0，Docker 可用内存 8 GB）上，用仓库里的 `observability/values-kps.yaml` 重新安装，再部署 `venue-api:lab3` 和 ServiceMonitor。

| 文件 | 内容 | 结果 |
|---|---|---|
| `01-environment.txt` | 节点、Helm release、Pod、ServiceMonitor | 监控组件 7 个 Pod 全部 Running |
| `02-targets.txt` | Prometheus 抓取目标 | 21 个全部 up，其中 API 2 个，等于副本数 |
| `03-endpoint-sample.txt` | 指标端点的原始输出（节选） | 标签含 `uri`、`method`、`status`，没有预约人等信息 |
| `04-load-test.txt` | 负载脚本输出，21:13:48～21:18:49 | 201 与 409 各 407 次；两个 Pod 各处理 1863、1800 个请求 |
| `05-promql.txt` | 该次负载的 PromQL 结果 | 201、409 次数与脚本输出一致 |
| `06-not-exposed.txt` | 经前端访问指标端点 | 404，没有对集群外暴露 |

高峰期（2 分钟窗口）的数值：

| 指标 | 结果 |
|---|---|
| 请求速率 | 约 17.4 次/秒，两个 Pod 分别约 9.0 和 8.4 |
| P95 响应时间 | 约 27 ms |
| 每个 API Pod 的 CPU | 约 0.12～0.13 核（上限 0.5 核） |

Prometheus 中状态码 200 的合计是 2853，比脚本的 2849 多 4 次，因为它统计的是 Pod 启动以来的所有业务请求，包含负载之外的零星访问。

这次是预演，用来确认链路可用。报告中的实验 A 以 Dashboard 完成后的正式执行为准。
