// Weight store: w_mem as 108 fakeram45_1024x32 banks, two 16-bit words per 32-bit row.
// One access per cycle (1RW): a write in LOAD, a read otherwise. rd_data is ready one edge after the read address,
// same timing as the old w_pipe[0] <= w_mem[addr]. Design: docs/design/05-synthesis.md.
module w_store #(
    parameter int WORDS = 221184  // 16-bit weight words, GROUPS * K
) (
    input  logic        clk,
    input  logic        we,        // write this edge (LOAD only), otherwise read
    input  logic [17:0] addr,      // word index, g*K + t
    input  logic [15:0] wdata,
    output logic [15:0] rd_data    // word read on the previous edge
);
    localparam int ROWS_PER_BANK = 1024;
    localparam int ROWS  = (WORDS + 1) / 2;                          // two words per row
    localparam int BANKS = (ROWS + ROWS_PER_BANK - 1) / ROWS_PER_BANK;  // 108 for the full layer
    localparam int BANK_W = $clog2(BANKS);                           // 7

    // split the word address: half picks the 16 bits, then the row splits into bank and macro address
    logic              half;
    logic [16:0]       row;
    logic [BANK_W-1:0] bank;
    assign half = addr[0];
    assign row  = addr[17:1];
    assign bank = BANK_W'(row >> 10);

    // the same word goes to both halves, the mask decides which half actually gets written
    logic [31:0] wd2, mask;
    assign wd2  = {wdata, wdata};
    assign mask = half ? 32'hFFFF_0000 : 32'h0000_FFFF;

    (* mem2reg *) logic [31:0] bank_q [BANKS];  // each macro's registered output. mem2reg so yosys treats it as wires, not a memory

    genvar b;
    generate
        for (b = 0; b < BANKS; b++) begin : g_bank
            fakeram45_1024x32 u_ram (
                .clk      (clk),
                .ce_in    (bank == BANK_W'(b)),  // only the addressed bank does anything, the rest hold
                .we_in    (we),
                .addr_in  (row[9:0]),
                .wd_in    (wd2),
                .w_mask_in(mask),
                .rd_out   (bank_q[b])
            );
        end
    endgenerate

    // bank and half of the read in flight, registered on the same edge as the macro read so they line up with bank_q
    logic [BANK_W-1:0] bank_q_sel;
    logic              half_q;
    always_ff @(posedge clk) begin
        if (!we) begin
            bank_q_sel <= bank;
            half_q     <= half;
        end
    end

    // 108:1 bank mux then the half select. This is the banking cost, it sits between the macro and the tile
    logic [31:0] row_q;
    assign row_q   = bank_q[bank_q_sel];
    assign rd_data = half_q ? row_q[31:16] : row_q[15:0];
endmodule
