function S = p208_core_perm(c1, c2, nperm, algo, doZh, doMInVIn, Q1, Q2, hz, C1, C2)
% Engine arm, the permutation test of GC2 and GC3 (spec P2-08 section 9.2). c1, c2: the 1 x a and 1 x b cells of the two groups' subject
% partitions; Q1, Q2: the groups' consensus Q; hz: the n x 4 matrix [h1 z1 h2 z2] of the groups' actual diversity and z; C1, C2: the groups'
% consensus partitions. One permutation: a random order of all a + b subjects (randsample), the first a to group 1 and the rest to group 2;
% each group's agreement divided by its size; the consensus of the chosen algorithm with 100 repetitions (B5; B1 when nothing is left to
% cluster); with doZh the z of the consensus and Hpos; with doMInVIn the partition distance of the two consensus partitions. Returns the
% variables GraphVar's permutation test writes, under the same names.
g = horzcat(c1, c2);
col = size(g, 2);
a = numel(c1);
for j = 1:nperm
    sh = randsample(1:col, col, false);
    gp = g(:, sh);
    [S.Q_group_1_perm(1, j), S.C_group_1_perm(:, j), S.Z_group_1_perm(:, j), S.h_group_1_perm(:, j)] = qczh(gp(:, 1:a), algo, doZh);
    [S.Q_group_2_perm(1, j), S.C_group_2_perm(:, j), S.Z_group_2_perm(:, j), S.h_group_2_perm(:, j)] = qczh(gp(:, a+1:end), algo, doZh);
    if doMInVIn == 1
        [S.VIn_group_perm(1, j), S.MIn_group_perm(1, j)] = partition_distance(S.C_group_1_perm(:, j), S.C_group_2_perm(:, j));
    end
end
dq = sort(abs(abs(S.Q_group_2_perm - S.Q_group_1_perm)));
S.q_final_delta = abs(abs(Q2 - Q1));
S.final_delta_q = dq;
S.P_Q = length(find(dq >= S.q_final_delta)) / nperm;
if doZh == 1
    S.final_delta_Z = sort(abs(abs(S.Z_group_2_perm - S.Z_group_1_perm)), 2);
    S.final_delta_h = sort(abs(abs(S.h_group_2_perm - S.h_group_1_perm)), 2);
    S.Z_final_delta = abs(abs(hz(:, 4) - hz(:, 2)));
    S.h_final_delta = abs(abs(hz(:, 3) - hz(:, 1)));
    for d = 1:size(S.final_delta_Z, 1)
        S.P_Z(d, :) = length(find(S.final_delta_Z(d, :) >= S.Z_final_delta(d, 1))) / nperm;
        S.P_h(d, :) = length(find(S.final_delta_h(d, :) >= S.h_final_delta(d, 1))) / nperm;
    end
end
if doMInVIn == 1
    [S.VIn, S.MIn] = partition_distance(C1, C2);
    S.final_VIn_group_perm = sort(abs(S.VIn_group_perm));
    S.P_VIn = length(find(S.final_VIn_group_perm >= S.VIn)) / nperm;
    S.final_MIn_group_perm = sort(abs(S.MIn_group_perm));
    S.P_MIn = length(find(S.final_MIn_group_perm <= S.MIn)) / nperm;
end
end

function [Q, C, Z, H] = qczh(Ci, algo, doZh)
agree = agreement(Ci);
agree = agree ./ numel(Ci);
[C, Q] = p208_adapted(agree, algo, 100);
if doZh == 1
    Z = module_degree_zscore(agree, C);
    [H, ~] = diversity_coef_sign(agree, C);
else
    Z = 0;
    H = 0;
end
end
