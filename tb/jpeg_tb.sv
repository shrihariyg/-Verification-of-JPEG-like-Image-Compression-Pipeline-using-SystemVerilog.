`timescale 1ns / 1ps

module jpeg_tb;

    // =========================================================
    // Clock and Reset
    // =========================================================
    reg clk;
    reg rst_n;

    initial begin
        clk = 0;
        forever #5 begin 
            clk = ~clk;
        end
    end

    // =========================================================
    // AXI Stream Input
    // =========================================================
    reg  [7:0] s_axis_tdata;
    reg        s_axis_tvalid;
    wire       s_axis_tready;
    reg        s_axis_tlast;

    // =========================================================
    // AXI Stream Output
    // =========================================================
    wire [7:0] m_axis_tdata;
    wire       m_axis_tvalid;
    reg        m_axis_tready;
    wire       m_axis_tlast;

    // =========================================================
    // DUT
    // =========================================================
    jpeg_dut_top dut (
        .clk(clk),
        .rst_n(rst_n),

        .s_axis_tdata(s_axis_tdata),
        .s_axis_tvalid(s_axis_tvalid),
        .s_axis_tready(s_axis_tready),
        .s_axis_tlast(s_axis_tlast),

        .m_axis_tdata(m_axis_tdata),
        .m_axis_tvalid(m_axis_tvalid),
        .m_axis_tready(m_axis_tready),
        .m_axis_tlast(m_axis_tlast)
    );

    // =========================================================
    // Statistics
    // =========================================================
    integer total_pixels_sent;
    integer total_bytes_received;
    integer total_blocks;
    integer stall_count;

    time start_time;
    time end_time;

    // =========================================================
    // Output Queue
    // =========================================================
    reg [7:0] output_queue [0:1048575];
    integer output_wr_ptr;

    // =========================================================
    // Main Test Sequence
    // =========================================================
    initial begin

        $display("========================================");
        $display(" JPEG Compression Testbench");
        $display("========================================");

        start_time = $time;

        init_signals();

        wait(rst_n == 1);

        @(posedge clk);

        test_single_block();
        test_multiple_blocks();
        test_frame_padding();
        test_backpressure();
        test_random_burst();
        
        // --- Reset and wait for lock ---
        rst_n = 0;
        #100;
        rst_n = 1;
        #200;

        // --- Test 6 : User Image File ---
        test_user_image("G:\\Python\\JPEG\\data\\input_pixels.hex", "G:\\Python\\JPEG\\data\\output_bits.hex");

        end_time = $time;

        print_results();

        $finish;
    end

    // =========================================================
    // Initialize Signals
    // =========================================================
    task init_signals;
    begin
        rst_n               = 0;

        s_axis_tdata        = 0;
        s_axis_tvalid       = 0;
        s_axis_tlast        = 0;

        m_axis_tready       = 1;

        total_pixels_sent   = 0;
        total_bytes_received= 0;
        total_blocks        = 0;
        stall_count         = 0;

        output_wr_ptr       = 0;

        #100;
        rst_n = 1;
        $display("rst_n set to 1 at %t", $time);

        #20;
    end
    endtask

    // =========================================================
    // Send One Pixel
    // =========================================================
    task send_pixel;
        input [7:0] data;
        input last;

    begin

        @(posedge clk);

        while (!s_axis_tready) begin
            @(posedge clk);
        end

        s_axis_tdata  = data;
        s_axis_tvalid = 1;
        s_axis_tlast  = last;

        total_pixels_sent = total_pixels_sent + 1;

        @(posedge clk);

        s_axis_tvalid = 0;
        s_axis_tlast  = 0;

    end
    endtask

    // =========================================================
    // Send 8x8 Block
    // =========================================================
    task send_block;

        input [7:0] block_data [0:63];

        integer i;

    begin

        for (i = 0; i < 64; i = i + 1) begin

            if (i == 63)
                send_pixel(block_data[i], 1'b1);
            else
                send_pixel(block_data[i], 1'b0);

        end

    end
    endtask

    // =========================================================
    // Output Monitor
    // =========================================================
    initial begin

        forever begin

            @(posedge clk);

            if (m_axis_tvalid && m_axis_tready) begin

                output_queue[output_wr_ptr] = m_axis_tdata;
                output_wr_ptr = output_wr_ptr + 1;

                total_bytes_received =
                    total_bytes_received + 1;

                if (m_axis_tlast)
                    total_blocks = total_blocks + 1;

            end

            if (!m_axis_tready && m_axis_tvalid)
                stall_count = stall_count + 1;

        end

    end

    // =========================================================
    // Test 1 : Single Block
    // =========================================================
    task test_single_block;

        reg [7:0] block_data [0:63];

        integer i;

    begin

        $display("\n--- Test 1 : Single Block ---");

        for (i = 0; i < 64; i = i + 1)
            block_data[i] = i * 4;

        send_block(block_data);

        #50000;

        $display("Sent Pixels   : %0d", total_pixels_sent);
        $display("Received Bytes: %0d", total_bytes_received);
        $display("Blocks        : %0d", total_blocks);

    end
    endtask

    // =========================================================
    // Test 2 : Multiple Blocks
    // =========================================================
    task test_multiple_blocks;

        reg [7:0] block_data [0:63];

        integer i;
        integer b;

    begin

        $display("\n--- Test 2 : Multiple Blocks ---");

        for (b = 0; b < 3; b = b + 1) begin

            for (i = 0; i < 64; i = i + 1)
                block_data[i] = $random;

            send_block(block_data);

        end

        #1000;

        $display("Blocks : %0d", total_blocks);

    end
    endtask

    // =========================================================
    // Test 3 : Padding Test
    // =========================================================
    task test_frame_padding;

        integer idx;

    begin

        $display("\n--- Test 3 : Frame Padding ---");

        for (idx = 0; idx < 10; idx = idx + 1) begin

            if (idx == 9)
                send_pixel(idx * 10, 1'b1);
            else
                send_pixel(idx * 10, 1'b0);

        end

        #1000;

        $display("Output Bytes : %0d",
                 total_bytes_received);

    end
    endtask

    // =========================================================
    // Test 4 : Backpressure
    // =========================================================
    task test_backpressure;

        integer i;

    begin

        $display("\n--- Test 4 : Backpressure ---");

        fork

            begin

                for (i = 0; i < 64; i = i + 1)
                    send_pixel($random, 1'b0);

                send_pixel(8'h00, 1'b1);

            end

            begin

                #800;
                m_axis_tready = 0;

                #600;
                m_axis_tready = 1;

            end

        join

        #1000;

        if (stall_count > 0)
            $display("Backpressure Detected");
        else
            $display("No Backpressure");

    end
    endtask

    // =========================================================
    // Test 5 : Random Burst
    // =========================================================
    task test_random_burst;

        reg [7:0] block_data [0:63];

        integer i;
        integer b;

    begin

        $display("\n--- Test 5 : Random Burst ---");

        for (b = 0; b < 5; b = b + 1) begin

            for (i = 0; i < 64; i = i + 1)
                block_data[i] = $random;

            send_block(block_data);

        end

        #2000;

        $display("Total Blocks : %0d", total_blocks);

    end
    endtask

    // =========================================================
    // Test User Image from File
    // =========================================================
    task test_user_image;
        input string in_file;
        input string out_file;
        integer f_in, f_out;
        integer status;
        reg [7:0] pixel;
        integer p_cnt;
        integer start_ptr;
    begin
        $display("\n--- Test 6 : User Image File (%s) ---", in_file);
        
        output_wr_ptr = 0;
        f_in = $fopen(in_file, "r");
        if (f_in == 0) begin
            $display("SKIP: Could not open %s", in_file);
            return;
        end
        
        f_out = $fopen(out_file, "w");
        start_ptr = 0;
        p_cnt = 0;
        while (!$feof(f_in)) begin
            status = $fscanf(f_in, "%h\n", pixel);
            if (status == 1) begin
                if (p_cnt == 460287) // Last pixel of 992x464 image
                    send_pixel(pixel, 1'b1);
                else
                    send_pixel(pixel, 1'b0);
                p_cnt = p_cnt + 1;
            end
        end
        
        $fclose(f_in);
        // Wait for pipeline to flush out remaining bytes
        #20000000;
        
        // Write ONLY the bytes received during this test to file
        for (integer i = start_ptr; i < output_wr_ptr; i = i + 1) begin
            $fwrite(f_out, "%02h\n", output_queue[i]);
        end
        $fclose(f_out);
        
        $display("User Image Processed: %d pixels", p_cnt);
        $display("Bits saved to: %s", out_file);
    end
    endtask

    // =========================================================
    // Print Results
    // =========================================================
    task print_results;
    begin

        $display("\n========================================");
        $display(" RESULTS SUMMARY");
        $display("========================================");

        $display("Simulation Time : %0t ns",
                 end_time - start_time);

        $display("Pixels Sent     : %0d",
                 total_pixels_sent);

        $display("Bytes Received  : %0d",
                 total_bytes_received);

        $display("Blocks Processed: %0d",
                 total_blocks);

        $display("========================================");

    end
    endtask

    // =========================================================
    // Watchdog Timeout
    // =========================================================
    initial begin
        #500000000; // 500ms timeout
        $display("ERROR : Simulation Timeout");
        $finish;
    end

endmodule