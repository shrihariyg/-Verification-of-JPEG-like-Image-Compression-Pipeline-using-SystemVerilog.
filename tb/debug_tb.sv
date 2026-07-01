`timescale 1ns / 1ps

module debug_tb;
    reg clk;
    reg rst_n;

    initial begin
        clk = 0;
        forever #5 clk = ~clk;
    end

    initial begin
        $display("--- Starting debug_tb ---");
        rst_n = 0;
        #100;
        rst_n = 1;
        $display("--- rst_n set to 1 at %t ---", $time);
        #100;
        $display("--- Finished debug_tb ---");
        $finish;
    end

    always @(posedge clk) begin
        if ($time < 100) $display("clk tick at %t", $time);
    end
endmodule
