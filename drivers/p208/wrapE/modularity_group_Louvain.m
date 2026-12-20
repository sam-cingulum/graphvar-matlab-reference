function resGroup = modularity_group_Louvain(Ci, result_path, threshold, type, doRandom, nRandom, randomFunction, groups_label, subj_agree)
% P2-08 battery, arm E: the engine's group step in place of GraphVar's (spec P2-08 section 9.1). Same arguments; the same files are written.
resGroup = [];
if nargin < 9, subj_agree = []; end
p208_group_save(Ci, result_path, threshold, type, doRandom, nRandom, groups_label, subj_agree, 1, 'Louvain');
end
