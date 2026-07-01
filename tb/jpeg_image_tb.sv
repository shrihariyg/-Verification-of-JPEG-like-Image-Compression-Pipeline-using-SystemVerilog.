`timescale 1ns / 1ps

module jpeg_image_tb;
    parameter IMG_WIDTH = 64;  // Must be multiple of 8
    parameter IMG_HEIGHT = 64; // Must be multiple of 8
    parameter TOTAL_PIXELS = IMG_WIDTH * IMG_HEIGHT;

    reg clk;
    reg rst_n;

    initial begin
        clk = 0;
        forever #5 clk = ~clk;
    end

    // AXI-Stream Signals
    reg  [7:0] s_axis_tdata;
    reg        s_axis_tvalid;
    wire       s_axis_tready;
    reg        s_axis_tlast;

    wire [7:0] m_axis_tdata;
    wire       m_axis_tvalid;
    reg        m_axis_tready;
    wire       m_axis_tlast;

    // DUT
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

    // Memory to hold input pixels
    reg [7:0] input_pixels [0:TOTAL_PIXELS-1];
    integer out_file;

    initial begin
        // Read input pixels
        $readmemh("input_pixels.hex", input_pixels);
        out_file = $fopen("output_bits.hex", "w");
        
        // Reset
        rst_n = 0;
        s_axis_tvalid = 0;
        s_axis_tlast = 0;
        m_axis_tready = 1;
        #100;
        rst_n = 1;
        #20;

        $display("Starting compression of %0dx%0d image...", IMG_WIDTH, IMG_HEIGHT);

        // Send pixels
        for (int i = 0; i < TOTAL_PIXELS; i++) begin
            @(posedge clk);
            while (!s_axis_tready) @(posedge clk);
            
            s_axis_tdata = input_pixels[i];
            s_axis_tvalid = 1;
            // Standard JPEG input doesn't need TLAST per block if the DUT handles it,
            // but our block_aligner might use it. 
            // In a real stream, we might only send TLAST at the end of the frame.
            s_axis_tlast = (i == TOTAL_PIXELS - 1);
            
            @(posedge clk);
            s_axis_tvalid = 0;
            s_axis_tlast = 0;
        end

        // Wait for all blocks to be processed
        // This is a bit tricky, we'll wait for some time or until no more activity
        repeat(1000) @(posedge clk);
        
        $display("Compression done.");
        $fclose(out_file);
        $finish;
    end

    // Record output bits
    always @(posedge clk) begin
        if (m_axis_tvalid && m_axis_tready) begin
            $fwrite(out_file, "%02x\n", m_axis_tdata);
        end
    end

endmodule
