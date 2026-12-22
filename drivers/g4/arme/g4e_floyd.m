function [H, P] = g4e_floyd(W)
% G4 battery (P2-12 section 4), used by g4e_path_trans and g4e_search_info: hop counts H and next nodes P of the shortest paths.
% Written only from P2-03 section 2, not from any toolbox file. Lengths 1 / W on every entry (+0 gives Inf). For k = 1 to n a route through k
% wins only when it is strictly shorter; every right-hand side is taken before the step.
W = full(W);
n = size(W, 1);
len = 1 ./ W;
H = double(W ~= 0);
P = repmat(1:n, n, 1);
for k = 1:n
    c = len(:, k) + len(k, :);
    won = len > c;
    viaH = H(:, k) + H(k, :);
    viaP = repmat(P(:, k), 1, n);
    len(won) = c(won);
    H(won) = viaH(won);
    P(won) = viaP(won);
end
H(1:n + 1:end) = 0;
P(1:n + 1:end) = 0;
end
