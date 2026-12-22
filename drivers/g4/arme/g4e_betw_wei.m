function [BC, EBC] = g4e_betw_wei(W)
% G4 battery, arm E body E3 (P2-12 section 4): weighted betweenness. BC is M60 (n x 1), EBC is M61 (n x n).
% Written only from P1-03 sections 1.1, 1.2 and 7.1, DEVIATIONS row 21 and Brandes (2001), not from any toolbox file.
% A closed node never comes back into a batch, also when a length is absorbed. Ties are decided on the computed sums.
W = full(W);
n = size(W, 1);
E = W ~= 0;
len = 1 ./ W;
BC = zeros(n, 1);
EBC = zeros(n);
for u = 1:n
    d = Inf(1, n);
    d(u) = 0;
    sig = zeros(1, n);
    sig(u) = 1;
    pred = false(n);
    isOpen = true(1, n);
    order = zeros(1, n);
    pos = n;
    batch = u;
    while true
        isOpen(batch) = false;
        for v = batch
            order(pos) = v;
            pos = pos - 1;
            c = d(v) + len(v, :);
            reach = E(v, :) & isOpen;
            shorter = reach & c < d;
            equal = reach & c == d;
            d(shorter) = c(shorter);
            sig(shorter) = sig(v);
            pred(:, shorter) = false;
            pred(v, shorter) = true;
            sig(equal) = sig(equal) + sig(v);
            pred(v, equal) = true;
        end
        m = min(d(isOpen));
        if isempty(m) || m == Inf
            break
        end
        batch = find(isOpen & d == m);
    end
    order(1:pos) = find(isOpen);
    dl = zeros(1, n);
    for t = 1:n - 1
        w = order(t);
        BC(w) = BC(w) + dl(w);
        for v = find(pred(:, w)).'
            x = ((1 + dl(w)) * sig(v)) / sig(w);
            dl(v) = dl(v) + x;
            EBC(v, w) = EBC(v, w) + x;
        end
    end
end
end
