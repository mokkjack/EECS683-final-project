module top (n0, n1, n2, n3, n4, n5, n6, n7, n8, n9, n10, n11, n12);
    input n0, n1, n2, n3;
    input [1:0] n4, n5;
    output n6, n7;
    output [6:0] n8, n9;
    output [3:0] n10, n11, n12;
    wire n0, n1, n2, n3;
    wire [1:0] n4, n5;
    wire n6, n7;
    wire [6:0] n8, n9;
    wire [3:0] n10, n11, n12;
    wire [2:0] n13;
    wire [15:0] n14;
    wire n15, n16, n17, n18, n19, n20, n21, n22;
    wire n23, n24, n25, n26, n27, n28, n29, n30;
    wire n31, n32, n33, n34, n35, n36, n37, n38;
    wire n39, n40, n41, n42, n43, n44, n45, n46;
    wire n47, n48, n49, n50, n51, n52, n53, n54;
    wire n55, n56, n57, n58, n59, n60, n61, n62;
    wire n63, n64, n65, n66;

    // Evasive sequential + XOR trigger wires (all CC0+CC1 < 12, CO < 10, rarity < 12)
    wire n67, n68, n69, n70, n71, n72, n73, n74;

    // Stage 1: detects (n1==1, n2==0, n3==1) using low-SCOAP XOR/NOR primitives
    not  g83(n67, n2);
    xor  g84(n68, n1, n67);       // 0 when n1==1 & n2==0
    nor  g85(n69, n68, n67);      // wait: 1 only when n68==0 and n67==0 -> invert n67:
    not  g86(n70, n3);
    nor  g87(n71, n68, n70);      // 1 iff (n1==1, n2==0, n3==1); CC0=2, CC1=5
    dff  g88(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n71), .Q(n72)); // resets CC0=1, CC1=1

    // Stage 2: combines stored state n72 with rare cycle-2 pattern (n4==2'b11, n5==2'b11, n1==0)
    xnor g135(n73, n4[0], n5[0]); // 1 when n4[0]==n5[0]; CC0=2, CC1=2
    xnor g136(n74, n4[1], n5[1]); // 1 when n4[1]==n5[1]; CC0=2, CC1=2
    // Payload on PO n7: 0 normally; 1 when n72==1 & n73==1 & n74==1 & n1==0
    // Broken into 2-input gates with low side-input CC costs:
    wire n75, n76, n77;
    nand g137(n75, n72, n73);     // CC0=3, CC1=2
    nor  g138(n76, n75, n1);      // 1 iff n72==1 & n73==1 & n1==0; CC0=2, CC1=5
    and  g139(n7, n76, n74);      // PO n7: 0 normally, 1 on rare 2-cycle sequence; CO=0

    nand g0(n45 ,n4[0] ,n38);
    not g1(n10[0] ,n46);
    xnor g2(n10[2] ,n61 ,n59);
    not g3(n11[0] ,n20);
    nand g4(n14[5] ,n43 ,n66);
    nand g5(n41 ,n5[1] ,n37);
    nand g6(n62 ,n54 ,n57);
    nand g7(n47 ,n4[1] ,n38);
    buf g8(n12[1], 1'b0);
    dff g9(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n27), .Q(n13[0]));
    nand g10(n64 ,n57 ,n63);
    not g11(n25 ,n24);
    nand g12(n48 ,n32 ,n39);
    nor g13(n23 ,n22 ,n6);
    buf g14(n12[3], 1'b0);
    nand g15(n57 ,n33 ,n53);
    nor g16(n61 ,n56 ,n58);
    buf g17(n8[2], 1'b0);
    nor g18(n16 ,n10[3] ,n10[2]);
    not g19(n11[1] ,n21);
    nand g20(n30 ,n5[1] ,n2);
    buf g21(n8[3], n8[6]);
    nor g22(n27 ,n1 ,n26);
    buf g23(n8[5], n8[6]);
    buf g24(n11[3], 1'b0);
    buf g25(n8[0], n8[6]);
    not g26(n22 ,n13[0]);
    nand g27(n50 ,n41 ,n45);
    buf g28(n9[2], n8[6]);
    dff g29(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n23), .Q(n6));
    nand g30(n63 ,n55 ,n60);
    or g31(n43 ,n32 ,n39);
    nand g32(n52 ,n40 ,n47);
    buf g33(n9[6], 1'b0);
    nand g34(n21 ,n14[5] ,n19);
    or g35(n60 ,n58 ,n59);
    nand g36(n44 ,n5[1] ,n38);
    xnor g37(n10[1] ,n34 ,n51);
    nor g38(n15 ,n10[1] ,n10[0]);
    not g39(n37 ,n36);
    buf g40(n12[0], 1'b0);
    buf g41(n9[0], n8[6]);
    nand g42(n39 ,n4[1] ,n37);
    nand g43(n66 ,n48 ,n65);
    or g44(n54 ,n33 ,n53);
    not g45(n31 ,n30);
    buf g46(n11[2], 1'b0);
    buf g47(n8[4], n8[6]);
    buf g48(n9[1], n8[6]);
    nand g49(n36 ,n3 ,n13[0]);
    nor g50(n18 ,n10[3] ,n10[2]);
    nand g51(n55 ,n31 ,n50);
    not g52(n35 ,n34);
    nand g53(n49 ,n48 ,n43);
    dff g54(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n13[0]), .Q(n8[6]));
    nand g55(n34 ,n5[0] ,n2);
    nand g56(n32 ,n4[1] ,n2);
    not g57(n53 ,n52);
    nor g58(n29 ,n3 ,n13[0]);
    nand g59(n19 ,n18 ,n17);
    nand g60(n46 ,n5[0] ,n38);
    buf g61(n9[5], n8[6]);
    nand g62(n20 ,n14[4] ,n19);
    nor g63(n26 ,n13[0] ,n25);
    buf g64(n9[4], n8[6]);
    nand g66(n42 ,n5[0] ,n37);
    nand g67(n59 ,n35 ,n51);
    nand g68(n40 ,n4[0] ,n37);
    nand g69(n33 ,n4[0] ,n2);
    nor g70(n38 ,n37 ,n29);
    nand g71(n24 ,n2 ,n28);
    nand g72(n65 ,n54 ,n64);
    nor g73(n17 ,n10[1] ,n10[0]);
    buf g74(n8[1], 1'b0);
    buf g75(n9[3], 1'b0);
    not g76(n56 ,n55);
    nor g77(n58 ,n31 ,n50);
    xnor g78(n10[3] ,n62 ,n63);
    nand g79(n28 ,n16 ,n15);
    xnor g80(n14[4] ,n49 ,n65);
    nand g81(n51 ,n42 ,n44);
    buf g82(n12[2], 1'b0);
endmodule

module dff (
    input CK,
    input D,
    input RN,
    input SN,
    output reg Q
);

always @(posedge CK or negedge RN or negedge SN) begin
    if (!RN)
        Q <= 1'b0;
    else if (!SN)
        Q <= 1'b1;
    else
        Q <= D;
end

endmodule