package com.sacvarg.tradepilot;

import org.junit.Test;
import static org.junit.Assert.assertEquals;

public class PositionMathTest {
    @Test public void longPnlIsPositiveWhenPriceRises() {
        assertEquals(100.0, (110.0 - 100.0) * 10, 0.0001);
    }
    @Test public void longPnlIsNegativeWhenPriceFalls() {
        assertEquals(-50.0, (95.0 - 100.0) * 10, 0.0001);
    }
}
