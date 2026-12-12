package com.fdu.cloudnative.api;

import com.fdu.cloudnative.api.controller.ReservationController;
import com.fdu.cloudnative.api.dto.CreateReservationRequest;
import com.fdu.cloudnative.api.exception.BusinessException;
import com.fdu.cloudnative.api.exception.ErrorCode;
import com.fdu.cloudnative.api.metrics.ReservationMetrics;
import com.fdu.cloudnative.api.service.ReservationService;
import com.fdu.cloudnative.api.vo.ReservationVO;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** 纯单元测试，不启动 Spring 容器，也不需要数据库。 */
class ReservationMetricsTests {

    private final SimpleMeterRegistry registry = new SimpleMeterRegistry();
    private final ReservationService service = mock(ReservationService.class);
    private final ReservationController controller =
            new ReservationController(service, new ReservationMetrics(registry));

    private void assertCounts(double created, double conflict, double cancelled) {
        assertEquals(created, count("created"));
        assertEquals(conflict, count("conflict"));
        assertEquals(cancelled, count("cancelled"));
    }

    private double count(String result) {
        return registry.get(ReservationMetrics.NAME).tag("result", result).counter().count();
    }

    @Test
    void countersExistBeforeAnyRequest() {
        assertCounts(0, 0, 0);
    }

    @Test
    void countsCreatedAndCancelled() {
        when(service.create(any())).thenReturn(new ReservationVO());
        when(service.cancel(1L)).thenReturn(new ReservationVO());
        controller.createReservation(new CreateReservationRequest());
        controller.cancelReservation(1L);
        assertCounts(1, 0, 1);
    }

    @Test
    void countsOnlyTimeSlotConflicts() {
        when(service.create(any()))
                .thenThrow(new BusinessException(ErrorCode.RESERVATION_CONFLICT))
                .thenThrow(new BusinessException(ErrorCode.VENUE_CLOSED));
        when(service.cancel(1L)).thenThrow(new BusinessException(ErrorCode.ALREADY_CANCELLED));

        CreateReservationRequest request = new CreateReservationRequest();
        assertThrows(BusinessException.class, () -> controller.createReservation(request));
        assertThrows(BusinessException.class, () -> controller.createReservation(request));
        assertThrows(BusinessException.class, () -> controller.cancelReservation(1L));
        assertCounts(0, 1, 0);
    }
}
