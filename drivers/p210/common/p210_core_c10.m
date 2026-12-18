function H = p210_core_c10(W)
% C10 (menu hneg_Louvain), the engine's function (DEVIATIONS 40): gamma 1 supplied to GraphVar's consensus helper, second output of diversity_coef_sign
C = modularity_louvain_cOut_und(W, 1);
[~, H] = diversity_coef_sign(W, C);
end
