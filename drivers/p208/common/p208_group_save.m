function p208_group_save(Ci, result_path, threshold, type, doRandom, nRandom, groups_label, subj_agree, algo, algoName)
% Engine arm: the group step of GC1 to GC3 (spec P2-08 section 9.1) and the files GraphVar's step writes (the names and the order of spec
% section 5): the engine's core (p208_core_group) computes, this function only stores. groups_label is a character row.
if doRandom > 0
    R = p208_core_group(Ci, algo, nRandom, subj_agree.Result_2);
else
    R = p208_core_group(Ci, algo, 0, {});
end
resultslist = {R.Q, R.Z, R.agree, R.C, R.Hneg, R.Hpos};
namelist = {'Q', 'Z-Score', 'Agreement_Matrix', 'Affiliation', 'Diversity_Neg', 'Diversity_Pos'};
if doRandom > 0
    C_iter = R.C_iter; %#ok<NASGU>
    save([result_path filesep 'GraphVars' filesep groups_label '_consensus_' algoName '_perm_C_' num2str(threshold*10) '_' num2str(type) '.mat'], 'C_iter', '-v7.3');
    resultslist{end+1} = R.P;
    namelist{end+1} = 'P_value';
    resultslist{end+1} = R.Q_distr;
    namelist{end+1} = 'random_Q_distribution';
end
for i_res = 1:length(resultslist)
    Result = resultslist{i_res}; %#ok<NASGU>
    save([result_path filesep 'GroupCommunity' filesep groups_label '_modularity_group_' algoName '_' namelist{i_res} '_' num2str(threshold*10) '_' num2str(type) '.mat'], 'Result', '-v7.3');
end
end
