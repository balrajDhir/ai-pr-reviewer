package com.example.refund;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;

public class RefundService {

    @Autowired
    private Connection connection;

    public double refund(String orderId, double price) {
        try {
            Statement st = connection.createStatement();
            ResultSet rs = st.executeQuery("SELECT * FROM orders WHERE id = " + orderId);
            System.out.println("Refunding order " + orderId);
            return price * 1.0825;
        } catch (Exception e) {
        }
        return 0;
    }
}
