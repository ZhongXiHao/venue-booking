package com.fdu.cloudnative.api.metrics;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.stereotype.Component;

/**
 * 预约业务计数器，Prometheus 中的名字是 venue_reservation_operations_total，用 result 标签区分结果。
 * HTTP 指标里的 409 还包含重复取消、场地重名，这里的 conflict 只统计时段冲突。
 * 标签只有三个固定取值，不放预约人、场地等信息。
 */
@Component
public class ReservationMetrics {
    public static final String NAME = "venue.reservation.operations";

    private final Counter created;
    private final Counter conflict;
    private final Counter cancelled;

    public ReservationMetrics(MeterRegistry registry) {
        // 启动时就注册，没有业务请求时也能查到 0
        this.created = counter(registry, "created");
        this.conflict = counter(registry, "conflict");
        this.cancelled = counter(registry, "cancelled");
    }

    private static Counter counter(MeterRegistry registry, String result) {
        return Counter.builder(NAME)
                .description("Reservation operations by result")
                .tag("result", result)
                .register(registry);
    }

    public void created() {
        created.increment();
    }

    public void conflict() {
        conflict.increment();
    }

    public void cancelled() {
        cancelled.increment();
    }
}
