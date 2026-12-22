function BC = g4e_betw_bin(W)
% G4 battery, arm E body E2 (P2-12 section 4): binary betweenness, M75. Output 1 x n.
% Written only from P2-02 sections 1 to 3 and DEVIATIONS row 25, not from any toolbox file.
% Section 1: distances from g4e_dist_bin; path counts sig, layer by layer, added from +0 in ascending k.
% Section 2: from the farthest layer inwards, the quotients (1 + dl) / sig are added from +0 in ascending w, then scaled once by sig.
% The additions are written out, because MATLAB's sum of a long vector uses another order (P1-00 PR8a). Section 3: sum of each column.
A = full(W) ~= 0;
n = size(A, 1);
L = g4e_dist_bin(A);
Delta = zeros(n);
for s = 1:n
    ls = L(s, :);
    top = max(ls(ls < Inf));
    sig = ones(1, n);
    for d = 2:top
        layer = (ls == d);
        sig(layer) = 0;
        for k = find(ls == d - 1)
            js = A(k, :) & layer;
            sig(js) = sig(js) + sig(k);
        end
    end
    dl = zeros(1, n);
    for d = top:-1:2
        y = zeros(1, n);
        near = (ls == d - 1);
        for w = find(ls == d)
            q = (1 + dl(w)) / sig(w);
            vs = A(:, w).' & near;
            y(vs) = y(vs) + q;
        end
        dl(near) = y(near) .* sig(near);
    end
    Delta(s, :) = dl;
end
BC = sum(Delta, 1);
end
