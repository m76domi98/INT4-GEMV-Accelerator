// Sim-only model of the ORFS Nangate45 SRAM stub fakeram45_1024x32: 1RW, synchronous read, per-bit write mask.
// Synthesis does not read this file. It links the macro from fakeram45_1024x32.lib as a black box.
// Same name and ports as the .lib cell, so the netlist and the sim instantiate the same thing.
module fakeram45_1024x32 (
    input  logic        clk,
    input  logic        ce_in,      // chip enable, nothing happens on an edge without it
    input  logic        we_in,      // with ce_in: write, otherwise read
    input  logic [9:0]  addr_in,
    input  logic [31:0] wd_in,
    input  logic [31:0] w_mask_in,  // 1 = write this bit, 0 = keep the old bit
    output logic [31:0] rd_out      // registered, holds until the next read
);
    logic [31:0] mem [1024];

    always_ff @(posedge clk) begin
        if (ce_in) begin
            if (we_in)
                mem[addr_in] <= (wd_in & w_mask_in) | (mem[addr_in] & ~w_mask_in);  // masked write, only the chosen half changes
            else
                rd_out <= mem[addr_in];
        end
    end
endmodule
