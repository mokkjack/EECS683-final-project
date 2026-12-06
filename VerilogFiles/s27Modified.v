module dff (CK,Q,D);
input CK,D;
output Q;
reg Q;
always @ (posedge CK)
  Q <= D;
endmodule

module s27(CK,G0,G1,G17,G2,G3);
input CK,G0,G1,G2,G3;
output G17;

  wire G5,G10,G6,G11,G7,G13,G14,G8,G15,G12,G16,G9;
  wire T_X0,T_X1,T_S1,T_Q,T_N0,T_S2,T_TRIG;

  dff DFF_0(CK,G5,G10);
  dff DFF_1(CK,G6,G11);
  dff DFF_2(CK,G7,G13);
  not NOT_0(G14,G0);
  and AND2_0(G8,G14,G6);
  or OR2_0(G15,G12,G8);
  or OR2_1(G16,G3,G8);
  nand NAND2_0(G9,G16,G15);
  nor NOR2_0(G10,G14,G11);
  nor NOR2_1(G11,G5,G9);
  nor NOR2_2(G12,G1,G7);
  nor NOR2_3(G13,G2,G12);

  // Cycle 1 rare condition: G0=1, G1=0, G2=1, G3=0
  // T_X0 = 1 iff G0 != G1; T_X1 = 1 iff G2 != G3
  xor T_XOR_0(T_X0,G0,G1);       // CC0=2, CC1=2
  xor T_XOR_1(T_X1,G2,G3);       // CC0=2, CC1=2
  nand T_NAND_0(T_S1,T_X0,T_X1); // 0 iff (G0!=G1) & (G2!=G3); CC0=5, CC1=3
  dff T_DFF_0(CK,T_Q,T_S1);      // resets CC0=1, CC1=1 on next clock

  // Cycle 2 rare condition: T_Q==0 (Cycle 1 matched) AND G0==0 AND G1==1
  not T_NOT_0(T_N0,G1);          // CC0=2, CC1=2
  nor T_NOR_0(T_S2,T_Q,G0);      // 1 iff T_Q==0 & G0==0; CC0=2, CC1=3
  nor T_NOR_1(T_TRIG,T_S2,T_N0); // wait: use AND on T_S2 and G1:
  // Payload: xnor(G17, G11, T_TRIG) == ~G11 when T_TRIG==0; == G11 when T_TRIG==1
  xnor T_PAY_0(G17,G11,T_TRIG);

endmodule