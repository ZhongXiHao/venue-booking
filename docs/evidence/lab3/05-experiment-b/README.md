# 实验 B：Kubernetes 工作负载观测

环境：minikube profile `k8s-lab`（3 节点），`monitoring` 中 `kps`（kube-prometheus-stack-94.6.0）。执行时间：2026-12-14（上海时间）。

| 文件 | 内容 |
|---|---|
| `01-baseline-kubectl.txt` | 实验前 `deploy/sts/ds/po/job/cronjob` 与节点 |
| `02-baseline-promql.txt` | 副本、DaemonSet、CronJob、重启次数的即时查询 |
| `03-manual-job-create.txt` | `POST /api/reports` 创建手动报告，Job 名 `report-4` |
| `04-manual-job-watch.txt` | Job 从 Running 到 Complete（约 17s） |
| `05-manual-job.yaml` | `report-4` 完整 YAML |
| `06-manual-job-promql.txt` | `kube_job_status_*` / `kube_job_complete` |
| `07-jobs-after-manual.txt` | 手动 Job 完成后的 `kubectl get jobs` |
| `08-cronjob-demo.txt` | 切换为每分钟调度 |
| `09-cronjob-watch.txt` | 首次调度观察（镜像问题见 `16-image-note.txt`） |
| `10-cronjob-jobs.txt` | 成功后的 Job / Pod / CronJob |
| `11-after-cron-promql.txt` | 调度时间、Job 终态、副本与 DaemonSet |
| `12-cronjob-restored.txt` | 恢复 `0 2 * * *` |
| `13-final-kubectl.txt` | 结束后工作负载快照 |
| `14-pvc-and-sts.txt` | PVC / StatefulSet（配合实验 C 数据保留说明） |
| `15-prom-replicas.png` | Prometheus：Deployment / StatefulSet 副本 |
| `16-prom-daemonset.png` | Prometheus：DaemonSet 与节点数 |
| `17-prom-jobs.png` | Prometheus：Job 成功与 CronJob 最近调度时间 |
| `16-image-note.txt` | 本机缺少 `venue-api:lab3` 时的处理说明 |

## 与 kubectl 对照结论

| 观测项 | PromQL 要点 | kubectl | 是否一致 |
|---|---|---|---|
| API Deployment | `spec_replicas=2`，`status_replicas_available=2` | `deployment/api 2/2` | 是 |
| database StatefulSet | `replicas=1`，`status_replicas_ready=1` | `statefulset/database 1/1` | 是 |
| 手动 Job `report-4` | `status_succeeded=1`，`complete{condition="true"}=1`，`active=0` | `Complete 1/1`，时长 17s | 是 |
| CronJob 调度 | `last_schedule_time` 有值；生成 `report-cron-*` Job | demo 期间 `*/1 * * * *`，已恢复 `0 2 * * *` | 是 |
| 定时 Job 结果 | `report-cron-29953991/92` succeeded=1 且 complete | `Complete 1/1` | 是 |
| DaemonSet `node-check` | desired=3，ready=3 | `DESIRED/READY 3/3` | 是 |
| 节点数 | `count(kube_node_info)=3` | 3 个 Ready 节点 | 是 |

说明：启用 demo 后首次调度曾因本机未加载 `venue-api:lab3` 出现 `ImagePullBackOff`；在三个节点将 `venue-api:lab2` 打上 `lab3` 标签后，后续调度成功。失败的 `report-cron-29953993` 是过渡期遗留，不影响上述成功样本。
