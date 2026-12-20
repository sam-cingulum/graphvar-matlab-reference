function [C, Q] = p208_adapted(d, algo, reps)
% Engine arm (spec P2-08 section 9.1, rule B1): the consensus helper of the chosen algorithm (1 Louvain, 0 Newman) on the agreement matrix d
% with tau = 0. When d has no non-zero entry off the diagonal the answer is C = 1..n (a column) and Q = NaN (the 0/0 word, as an edgeless
% graph gives, P2-06 section 2.4); GraphVar's helper has no Q in that case and stops.
n = size(d, 1);
if nnz(d .* ~eye(n)) == 0
    C = (1:n)';
    z = 0;
    Q = z / z;
elseif algo == 1
    [C, Q] = consensus_adapted_louvain(d, 0, reps);
else
    [C, Q] = consensus_adapted_newman(d, 0, reps);
end
end
