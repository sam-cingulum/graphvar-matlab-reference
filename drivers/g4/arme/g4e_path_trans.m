function T = g4e_path_trans(W)
% G4 battery, arm E body E7 (P2-12 section 4): path transitivity, M77 (and M76). Output n x n.
% Written only from P2-03 sections 1 to 4 and Goni et al. (2014), not from any toolbox file. DEVIATIONS row 29: the walk goes on until j.
% Input without a -0. All sums run strictly left to right from +0 and are written out: MATLAB's sum of a long vector uses another order.
W = full(W);
n = size(W, 1);
% section 1: the overlap of the neighbourhoods of i and j, for all j > i at once
M = zeros(n);
for i = 1:n - 1
    js = (i + 1:n).';
    x = zeros(numel(js), 1);
    y = x;
    z = x;
    for k = 1:n
        b = W(js, k);
        notJ = js ~= k;
        if k ~= i
            if W(i, k) ~= 0
                both = notJ & b ~= 0;
                x(both) = (x(both) + W(i, k)) + b(both);
            end
            z = z + b;
        end
        y(notJ) = y(notJ) + W(i, k);
    end
    M(js, i) = x ./ (y + z);
    M(i, js) = M(js, i);
end
% sections 2 to 4
[H, P] = g4e_floyd(W);
T = zeros(n);
for i = 1:n - 1
    for j = i + 1:n
        K = 0;
        s = 0;
        if H(i, j) ~= 0
            p = g4e_walk(P, i, j);
            K = numel(p);
            for t = 1:K - 1
                for l = t + 1:K
                    s = s + M(p(t), p(l));
                end
            end
        end
        T(i, j) = (2 * s) / (K * (K - 1));
    end
end
T = T + T.';
end
