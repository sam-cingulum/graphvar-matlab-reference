function resGroup = modularity_group_Louvain(Ci, result_path, threshold, type, doRandom, nRandom, randomFunction, groups_label, subj_agree)
% P2-08 run 5, arm E: drivers/p208r4/wrapE's engine group step (spec P2-08 section 9.1) plus the naming hook of the run-5 design, section
% 3.3: in a numeric-label job p208_sel_cell also gives the file name's label text; otherwise it is groups_label. The same files are written.
resGroup = [];
if nargin < 9, subj_agree = []; end
[Ci, groups_label] = p208_sel_cell(Ci, groups_label);
p208_group_save(Ci, result_path, threshold, type, doRandom, nRandom, groups_label, subj_agree, 1, 'Louvain');
end
