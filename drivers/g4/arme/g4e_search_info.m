function SI = g4e_search_info(A)
% G4 battery, arm E body E9 (P2-12 section 4): search information, M120. Output n x n.
% Written only from P2-09 sections 2, 3 and 5.3 and P2-03 sections 2 and 3, not from any toolbox file. DEVIATIONS row 61: the matrix counts as
% symmetric only when every entry equals its mirror, after the removal of the nodes without out-edges. Input without a -0.
% The left division and log2 are MATLAB's own. The step products run strictly left to right (section 4, PR22) and are written out.
A = full(A);
n = size(A, 1);
SI = NaN(n);
keep = find(sum(A, 2) ~= 0).';
N = numel(keep);
if N == 0
    return
end
B = A(keep, keep);
T = diag(sum(B, 2)) \ B;
both = all(all(B == B.'));
[H, P] = g4e_floyd(B);
S = zeros(N);
S(1:N + 1:end) = NaN;
for i = 1:N
    if both
        js = i + 1:N;
    else
        js = [1:i - 1, i + 1:N];
    end
    for j = js
        if H(i, j) == 0
            S(i, j) = Inf;
            if both
                S(j, i) = Inf;
            end
            continue
        end
        p = g4e_walk(P, i, j);
        K = numel(p);
        f = zeros(1, K - 1);
        f(1) = T(p(1), p(2));
        for z = 2:K - 1
            f(z) = T(p(z), p(z + 1)) / (1 - T(p(z - 1), p(z)));
        end
        S(i, j) = -log2(product(f));
        if both
            b = zeros(1, K - 1);
            b(K - 1) = T(p(K), p(K - 1));
            for z = 2:K - 1
                b(K - z) = T(p(K - z + 1), p(K - z)) / (1 - T(p(K - z + 2), p(K - z + 1)));
            end
            S(j, i) = -log2(product(b));
        end
    end
end
SI(keep, keep) = S;
end

function r = product(f)
r = f(1);
for k = 2:numel(f)
    r = r * f(k);
end
end
