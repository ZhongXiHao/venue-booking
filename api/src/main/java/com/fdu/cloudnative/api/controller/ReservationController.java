package com.fdu.cloudnative.api.controller;

import com.fdu.cloudnative.api.common.PageResult;
import com.fdu.cloudnative.api.common.Result;
import com.fdu.cloudnative.api.dto.CreateReservationRequest;
import com.fdu.cloudnative.api.entity.ReservationStatus;
import com.fdu.cloudnative.api.exception.BusinessException;
import com.fdu.cloudnative.api.exception.ErrorCode;
import com.fdu.cloudnative.api.metrics.ReservationMetrics;
import com.fdu.cloudnative.api.service.ReservationService;
import com.fdu.cloudnative.api.vo.ReservationVO;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("/reservations")
public class ReservationController {
    private final ReservationService reservationService;
    private final ReservationMetrics reservationMetrics;

    public ReservationController(ReservationService reservationService, ReservationMetrics reservationMetrics) {
        this.reservationService = reservationService;
        this.reservationMetrics = reservationMetrics;
    }

    @PostMapping
    public ResponseEntity<Result<ReservationVO>> createReservation(@RequestBody @Validated CreateReservationRequest createReservationRequest) {
        ReservationVO reservationVO;
        try {
            reservationVO = reservationService.create(createReservationRequest);
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.RESERVATION_CONFLICT) {
                reservationMetrics.conflict();
            }
            throw e;
        }
        // 在 Service 返回之后计数：此时事务已提交，回滚的预约不会被算进去
        reservationMetrics.created();
        return ResponseEntity.status(HttpStatus.CREATED).body(Result.success("预约创建成功", reservationVO));
    }

    @GetMapping
    public ResponseEntity<Result<PageResult<ReservationVO>>> listReservations(
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "10") int pageSize,
            @RequestParam(required = false) Long venueId,
            @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) @RequestParam(required = false) LocalDate reservationDate,
            @RequestParam(required = false) ReservationStatus status
    ) {
        PageResult<ReservationVO> list = reservationService.list(page, pageSize, venueId, reservationDate, status);
        return ResponseEntity.ok(Result.success(list));
    }

    @GetMapping("/{id}")
    public ResponseEntity<Result<ReservationVO>> getReservationById(@PathVariable Long id) {
        ReservationVO reservationVO = reservationService.getById(id);
        return ResponseEntity.ok(Result.success(reservationVO));
    }

    @PostMapping("/{id}/cancel")
    public ResponseEntity<Result<ReservationVO>> cancelReservation(@PathVariable Long id) {
        ReservationVO reservationVO = reservationService.cancel(id);
        reservationMetrics.cancelled();
        return ResponseEntity.ok(Result.success("预约已取消", reservationVO));
    }
}
