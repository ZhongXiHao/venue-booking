# 场地预约系统 · Grafana 使用说明

打开包含 `api/`、`frontend/`、`k8s/` 和 `observability/` 的仓库根目录。这里的命令都从项目根目录执行。沿用主 README 第 6.1 至 6.3 节中的 `kps`、`monitoring` 和 API ServiceMonitor。无需修改前端、后端、数据库或现有 Helm 配置。

## 导入方式二选一

**直接导入**适合在其他 Grafana 中使用。只需上传 [venue-booking.json](venue-booking.json)，无需上传整个压缩包。在两个终端分别启动端口转发。

```sh
kubectl -n monitoring port-forward svc/kps-grafana 3000:80
kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090:9090
```

1. 访问 [Grafana](http://localhost:3000)，按项目主 README 的说明登录。进入 **Dashboards → New → Import**，上传 JSON，选定文件夹并导入。若提示 UID 冲突，需要并存时修改新仪表盘 UID。
2. 在顶部 **Prometheus** 下拉框选择当前集群的数据源。默认匹配项目里的 UID `prometheus`，其他实例可直接改选并保存当前变量值。目标实例需要有可访问该集群的 Prometheus 数据源。
3. 将 **namespace** 设为 `venue-booking`。列表从名为 `api` 的 Deployment 生成，保持单选。默认上海时区、最近 15 分钟、每 15 秒刷新。面板标题旁的说明包含时间窗口。
4. 在 Grafana Explore 用同一数据源运行下方查询。正常双副本时应有两个不同的 Pod，各自取值 1。它能确认 Grafana 查询通路，直接访问 Prometheus 只能检查采集端。

```promql
max by (pod) (up{namespace="venue-booking",service="api",endpoint="http",pod=~"api-.+"})
```

**通过 ConfigMap 加载**适合项目已启用的 Grafana sidecar。先预览，再由集群操作者部署。仅创建或更新 `monitoring/venue-booking-lab3-dashboard`，不会重启业务 Pod。该方式与手动导入共用 UID，请勿在同一 Grafana 同时启用。

```sh
kubectl kustomize observability/dashboards
kubectl apply -k observability/dashboards
kubectl -n monitoring get configmap venue-booking-lab3-dashboard --show-labels
```

加载后在 Grafana 搜索 `venue-booking` 或“场地预约系统”。若使用 ConfigMap，请更新源 JSON 并重新应用，避免界面改动在下一次同步时丢失。

## 读取面板

| 分组 | 编号 | 对照重点 |
|---|---|---|
| 请求量 | 1.1–1.8 | 当前速率、5xx 比例、P95、可用副本，随后按状态码、Pod、接口和预约操作拆分 |
| 错误 | 2.1–2.2 | 409 包含不同业务冲突。时段冲突率仅统计专用业务计数器。HTTP 5xx 单算 |
| 响应时间 | 3.1–3.2 | 直方图 P50、P95、P99 与加权均值，分 Pod 的 P95 |
| 资源使用 | 4.1–4.2 | 命名空间内所有有采样的 Pod 的 CPU 核数和内存工作集 MiB |
| 工作负载状态 | 5.1–5.6 | API、前端、数据库的副本对照，Pod 重启次数，API 就绪与抓取状态 |
| 后台任务 | 6.1–6.8 | 手动与定时 Job 的启动和终态、重试，DaemonSet 期望和就绪数与节点总数 |

[PromQL.md](PromQL.md) 与 JSON 中的查询按面板编号和查询字母逐一对应。1.1–1.4、6.1–6.3 和 6.7–6.8 取所选范围**结束时刻**，其余展示整段曲线。选中绝对时间段可锁定一次实验。想看负载高峰时的卡片，应把右端点移到高峰内。

## 只读核查

离线检查不需要端口转发，在线检查请保持 9090 端口转发。使用 Python 3.9 或更高版本，无第三方依赖。Windows 可用 `py -3` 替换 `python`。脚本直接请求 Prometheus，不创建任务、不发压测请求、不修改任何集群对象。

```sh
python observability/dashboards/check_dashboard.py --offline
python observability/dashboards/check_dashboard.py --namespace venue-booking --minutes 15
```

- `--offline` 检查分组、布局、变量、必需指标和查询索引的一致性，无需网络。
- 默认核对实时抓取目标和期望副本数，再对整份 JSON 求值。指定 `--end` 加 Unix 秒数可复查历史窗口，此时跳过实时目标检查。只有 Prometheus 仍保留的数据可回放。
- `OK` 表示存在有限数值，含真实的零。`EMPTY` 表示单条查询无有效值，失败条件从未出现时可能正常。`CHECK` 表示整个面板缺数据、DaemonSet 对照值缺失或目标数异常。`ERROR` 表示请求或解析失败。退出码 0 表示各面板有样本且没有检查错误，1 表示请求出错，2 表示需要核实缺数据或目标状态。
- 脚本也会列出窗口内有流量的 Pod、是否出现 409、手动和定时 Job 是否存在。这些是可见性提示。尚未发生的实验事件不会被伪造为成功。脚本不能验证浏览器渲染或替代 Grafana 数据源验收。

只有 6.6 的集群节点总数不受 namespace 约束。5.3 单独显示 StatefulSet 的期望、Ready 与 Available。若当前 kube-state-metrics 没有 available 序列，只对照 Ready 并标明口径。5.4 统计当前 Pod 内所有普通容器的累计重启次数。删除整个 Pod 后新 Pod 的计数从头开始。6.7 和 6.8 仅统计选定终点尚存在的 Job，可调整右端点回看已被清理的对象。

## 实验时的查看顺序

- **A**　使用已有 `sh scripts/load-test.sh` 时记下起止时间。覆盖前后各约 1 分钟，查看 1.5、1.6、2.1、3.1、4.1。取两个 Pod 同时有流量的区间比较，1 分钟曲线比 2 分钟曲线响应更快。起跑前先发少量业务请求，等至少两次抓取。
- **B**　执行下方只读命令，对照 5.1–5.3 与 6.1–6.8。手动报告从现有前端触发。定时任务由集群同学按项目说明安排。未调度前 6.2 可能为空，尚无报告任务时 6.4–6.5 可以为空。短任务可能在两次抓取间结束，完成条件会随保留的 Job 对象继续可见。
- **C**　在组员执行恢复实验时，使用同一绝对时间段对齐 1.6、2.1、3.2、5.1、5.4–5.6。若涉及数据库，再对照 5.3。保留旧 Pod 与新 Pod 名称。抓取间隔是 15 秒，短暂缺口可能漏采，准确时点应以集群事件和操作记录为准。负载日志中的 `000` 不会自动转成 API 的 HTTP 5xx。

```sh
kubectl get nodes
kubectl -n venue-booking get deployment,statefulset,daemonset
kubectl -n venue-booking get pods,job,cronjob -o wide
```

### 排查空值

先查数据源和命名空间，再检查 [Prometheus Targets](http://localhost:9090/targets) 的 `serviceMonitor/venue-booking/api/0`。若 1.6 有数据但 5.6 无数据，在 Explore 查看 `up{namespace="venue-booking",pod=~"api-.+"}` 的 service、endpoint 标签是否与项目的 ServiceMonitor 一致。若 5.5 为空，检查 kube-state-metrics 是否提供 `kube_pod_status_ready`。报告终态使用 `kube_job_complete` 与 `kube_job_failed` 的 true 条件，未启用时可先核对 Job 对象及 6.5 的 Pod 数。失败 Pod 可能随后重试成功，不能代替业务报告失败计数。未采集到的状态保留空值。
