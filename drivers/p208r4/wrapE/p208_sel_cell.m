function Ci = p208_sel_cell(Ci, groups_label)
% P2-08 run 4, arm E: the engine's groups at the group step (design section 6.2 step 3; spec P2-08 v0.4.3 section 9.1, DEVIATIONS 74 and 76).
% When the driver's hook set P208.sel (an arm-E GC2 job: the two labels and their file positions from p208_select), the cell GraphVar
% passed is replaced by the stored per-subject partitions P208.subjC at the positions of the group whose label EQUALS groups_label, in the
% orientation of the cell GraphVar passed. Otherwise (arm-E GC1 and GC3, P208.sel empty) the cell is returned unchanged. It selects
% stored values only and computes nothing. A label that is not one of the two, or a position without a stored partition, stops the job
% with a harness-only error (it would mean the hook and GraphVar's call disagree; run 4 has no such job). Each use is logged in
% P208.selUsed for the record's notes.
global P208
if ~isfield(P208, 'sel') || isempty(P208.sel)
    return
end
g = find(strcmp(P208.sel.labels, groups_label));
if numel(g) ~= 1
    error('P208:wrapE:label', 'p208_sel_cell: the group label passed (%s) is not exactly one of the selected labels', groups_label);
end
pos = P208.sel.idx{g};
if isempty(pos) || max(pos) > numel(P208.subjC)
    error('P208:wrapE:subjC', 'p208_sel_cell: group %d needs positions up to %d, but %d per-subject partitions were stored', g, max([pos 0]), ...
        numel(P208.subjC));
end
passed = numel(Ci);
col = size(Ci, 1) > 1 && size(Ci, 2) == 1;
Ci = P208.subjC(pos);
if col
    Ci = Ci(:);
else
    Ci = reshape(Ci, 1, []);
end
P208.selUsed{end + 1} = struct('label', groups_label, 'group', g, 'positions', pos, 'passed', passed, 'stored', numel(P208.subjC));
end
