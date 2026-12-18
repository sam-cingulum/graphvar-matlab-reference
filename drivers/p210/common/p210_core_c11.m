function H = p210_core_c11(W)
% C11 (menu hpos_Louvain), the engine's function (DEVIATIONS 40): gamma 1 supplied, first output of diversity_coef_sign
C = modularity_louvain_cOut_und(W, 1);
[H, ~] = diversity_coef_sign(W, C);
end
