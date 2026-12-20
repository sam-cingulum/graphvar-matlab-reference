function R = p208_core_group(Ci, algo, nRandom, subjAgree)
% Engine arm, group step of GC1 to GC3 (spec P2-08 section 9.1). Ci: the 1 x nSub cell of the subjects' consensus partitions; subjAgree: the
% subjects' agreement matrices (used only when nRandom > 0). Returns the fields Q, Z, agree, C, Hneg, Hpos and, with nRandom > 0, P and
% Q_distr and C_iter. Rules: the agreement of the partitions divided by their number; the consensus of the chosen algorithm with 1000
% repetitions (B1: Q = NaN when nothing is left to cluster); Z and the diversity of the consensus on the agreement matrix; the null
% (B2): for each of nRandom iterations a null model of every subject's agreement matrix, their sum divided by the number of subjects, and the
% consensus of the SAME algorithm (1000 repetitions); the null Q values sorted ascending; P (B3) = the count of null Q values that are
% >= Q, divided by nRandom.
nSub = numel(Ci);
agree = agreement(Ci);
agree = agree ./ nSub;
[C, Q] = p208_adapted(agree, algo, 1000);
Z = module_degree_zscore(agree, C);
[Hpos, Hneg] = diversity_coef_sign(agree, C);
R = struct('Q', Q, 'Z', Z, 'agree', agree, 'C', C, 'Hneg', Hneg, 'Hpos', Hpos);
if nRandom > 0
    Cit = cell(nRandom, 1);
    Qit = cell(nRandom, 1);
    for i = 1:nRandom
        ri = cell(numel(subjAgree), 1);
        for j = 1:numel(subjAgree)
            ri{j} = c_null_model_und_sign(subjAgree{j}, 5);
        end
        s = sum(cat(3, ri{:}), 3) ./ nSub;
        [Cit{i}, Qit{i}] = p208_adapted(s, algo, 1000);
    end
    Qd = sort(cell2mat(Qit));
    R.Q_distr = Qd;
    R.P = length(find(Qd >= Q)) / nRandom;
    R.C_iter = Cit;
end
end
