function H = p210_core_c11(W)
% C11 (menu "Diversity Coefficient Louvain - Positive Output - UND", GraphVar function hpos_Louvain), the engine's function.
% SOURCE OF THIS FILE (the only one): graphvar-spec/P2-06-communities.md section 5.1 (the hpos_Louvain, hneg_Louvain bullet and the
% modularity_louvain_cOut_und bullet) and section 3.4 (row C11: as C10, first output); graphvar-spec/P2-10-job-path.md section 4
% ("Arm E functions") and section 11 points 11 and 12 (the harness core must measure the engine's rule on a signed W);
% graphvar-spec/P2-11-g3-job-battery.md section 4.1 and the H6 row; DEVIATIONS.md rows 40 (GraphVar's items call the consensus helper
% without gamma and fail with MATLAB:minrhs; the engine supplies gamma = 1) and 41 (every engine community_louvain call uses
% negative_asym). Written from that wording and nothing else: no GraphVar or BCT file was open while it was written.
% What it computes, in the spec's words: GraphVar's consensus helper modularity_louvain_cOut_und(W, gamma) with gamma = 1 (1000 Louvain
% runs, agreement, consensus_und(agree, 0, 70); first output C, n x 1), then diversity_coef_sign(W, C); the FIRST output (the positive-
% weight diversity, n x 1) is the result. This file names no objective: the helper's bare community_louvain(W, gamma) call reaches the
% objective negative_asym on a signed W through the H5 wrapper (P2-11 section 4.1, branch signed; DEVIATIONS 41), and BCT 2019's own
% default on a W with no negative entry, which is the same word for word (P2-06 section 2.5).
C = modularity_louvain_cOut_und(W, 1);
[H, ~] = diversity_coef_sign(W, C);
end
