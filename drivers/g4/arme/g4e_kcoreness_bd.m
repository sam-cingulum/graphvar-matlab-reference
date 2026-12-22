function core = g4e_kcoreness_bd(W)
% G4 battery, arm E body E4 (P2-12 section 4): directed k-coreness, M26. Output 1 x n.
% Written only from P1-02 M25 steps 3 and 4 and M26, and DEVIATIONS row 15, not from any toolbox file.
% For every level k = 1 to n, starting again from the whole graph: remove all nodes with 0 < degree < k at once, count again, until none is
% left to remove. The degree is in plus out, for the peeling and for the count. The value is the largest level at which a node still has an
% edge. The levels end at n, although a dense directed graph can have a core at a higher level (row 15).
A = double(full(W) ~= 0);
n = size(A, 1);
core = zeros(1, n);
for k = 1:n
    B = A;
    while true
        deg = sum(B, 1) + sum(B, 2).';
        gone = deg > 0 & deg < k;
        if ~any(gone)
            break
        end
        B(gone, :) = 0;
        B(:, gone) = 0;
    end
    core(deg > 0) = k;
end
end
