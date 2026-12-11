# Lab 3 监控栈就绪通知（给后端 / 前端）

时间：2026-12-10　集群：minikube profile `k8s-lab`（3 节点）　安装者：集群/数据库同学

## 已就绪

| 项 | 值 |
| --- | --- |
| Helm release | `kps`，namespace `monitoring` |
| Chart / App | `kube-prometheus-stack-94.6.0` / `v0.95.2`（Grafana 13.4.0） |
| Values | `observability/values-kps.yaml`（Alertmanager 与 controller-manager/scheduler/etcd/kube-proxy 抓取已关闭） |
| Pod | monitoring 下 7 个 Pod 全部 Running（Grafana、operator、kube-state-metrics、3x node-exporter、Prometheus） |
| Targets | 18 个活动 Target 全部 UP（apiserver / coredns / kubelet(+cAdvisor) / kube-state-metrics / node-exporter / grafana / operator / prometheus） |

证据：`docs/evidence/lab3/01-install/`、`docs/evidence/lab3/02-verify/`。

## 访问方式（各自本机执行）

```powershell
kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090
kubectl port-forward -n monitoring svc/kps-grafana 3000:80
# Grafana 账号 admin，密码从 Secret 读取（不要写进文档/截图）：
kubectl get secret -n monitoring kps-grafana -o jsonpath="{.data.admin-password}" |
  % { [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($_)) }
```

Grafana 已预置 Prometheus 数据源（uid `prometheus`），带 `grafana_dashboard=1` 标签的 ConfigMap 会被自动加载为 Dashboard。

## 给后端：ServiceMonitor

- Prometheus **只发现带 `release: kps` 标签**的 ServiceMonitor/PodMonitor/PrometheusRule，缺标签则不会被抓取。
- `venue-booking/api` Service：端口名 `http`（8080），指标路径 `/api/actuator/prometheus`。目前 monitoring 之外还**没有**任何 api 的 ServiceMonitor（`kubectl get servicemonitor -A` 只有 kps 自带的 8 个）。
- 参考：

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: api
  namespace: venue-booking
  labels:
    release: kps
spec:
  selector:
    matchLabels: {}   # 需与 api Service 的 labels 对应，请以实际 Service labels 为准
  endpoints:
    - port: http
      path: /api/actuator/prometheus
      interval: 15s
```

- 该 ServiceMonitor 放在 `k8s/` 下并随 kustomize 部署；apply 后在 Prometheus Targets 页应看到 `serviceMonitor/venue-booking/api/0`。

## 给前端：可用的指标（均已在 Prometheus 中验证存在）

- 资源（cAdvisor）：`container_cpu_usage_seconds_total`、`container_memory_working_set_bytes`
  - 例：`sum by (pod)(rate(container_cpu_usage_seconds_total{namespace="venue-booking",container!=""}[5m]))`
- Pod 状态 / 重启：`kube_pod_status_phase`、`kube_pod_container_status_restarts_total`
- 副本：`kube_deployment_spec_replicas`、`kube_deployment_status_replicas_available`、`kube_statefulset_replicas`、`kube_statefulset_status_replicas_ready`
- DaemonSet / 节点：`kube_daemonset_status_desired_number_scheduled`、`kube_daemonset_status_number_ready`、`kube_node_info`
- CronJob：`kube_cronjob_next_schedule_time`、`kube_cronjob_status_active`

### 注意：以下 Job 类指标当前「暂无数据」，不是故障

`kube_job_status_start_time`、`kube_job_status_active`、`kube_job_status_succeeded`、`kube_job_status_failed`、`kube_job_complete`、`kube_cronjob_status_last_schedule_time`

原因：kube-state-metrics 只在对象存在时输出序列。当前 `venue-booking` 里没有任何 Job，`report-cron`（`0 2 * * *`）也从未调度过。通过 `POST /api/reports` 创建手动 Job，或做实验 B 的每分钟 CronJob 之后，这些指标会出现。Dashboard 面板请预期这一情况（可显示 "No data" 或用 `or vector(0)` 兜底）。

## 备注

- 本机资源有限，查询偶发较慢；Prometheus retention 3d、抓取间隔 15s。
- 卸载：`helm uninstall kps -n monitoring`（CRD 不会自动删除）。
