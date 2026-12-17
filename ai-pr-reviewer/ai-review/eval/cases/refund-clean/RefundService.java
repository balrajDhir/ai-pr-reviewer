package com.example.refund;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Clock;
import java.time.Duration;
import java.util.Objects;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class RefundService {

    private static final Logger log = LoggerFactory.getLogger(RefundService.class);
    private static final Duration REFUND_WINDOW = Duration.ofDays(90);

    private final OrderRepository orders;
    private final Clock clock;

    public RefundService(OrderRepository orders, Clock clock) {
        this.orders = Objects.requireNonNull(orders, "orders");
        this.clock = Objects.requireNonNull(clock, "clock");
    }

    public BigDecimal refund(String orderId) {
        Objects.requireNonNull(orderId, "orderId");
        Order order = orders.findById(orderId)
                .orElseThrow(() -> new OrderNotFoundException(orderId));

        if (order.placedAt().plus(REFUND_WINDOW).isBefore(clock.instant())) {
            throw new RefundNotAllowedException(orderId);
        }

        BigDecimal amount = order.shippedItems().stream()
                .map(Item::price)
                .reduce(BigDecimal.ZERO, BigDecimal::add)
                .setScale(2, RoundingMode.HALF_UP);

        log.info("Refund {} calculated for order {}", amount, orderId);
        return amount;
    }
}
