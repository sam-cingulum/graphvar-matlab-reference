function resGroup = modularity_group_Louvain(Ci, result_path, threshold, type, doRandom, nRandom, randomFunction, groups_label, subj_agree)
% P2-08 run 4, arm E: drivers/p208/wrapE's engine group step (spec P2-08 section 9.1), plus the hook of design section 6.2 step 3: in an
% arm-E GC2 job the cell is the engine's group (p208_sel_cell). Same arguments; the same files are written.
resGroup = [];
if nargin < 9, subj_agree = []; end
Ci = p208_sel_cell(Ci, groups_label);
p208_group_save(Ci, result_path, threshold, type, doRandom, nRandom, groups_label, subj_agree, 1, 'Louvain');
end
