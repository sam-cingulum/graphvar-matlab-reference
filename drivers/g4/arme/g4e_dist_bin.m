function D = g4e_dist_bin(W)
% G4 battery, arm E body E1 (P2-12 section 4): binary distances, M05.
% Written only from P1-02 M05 and DEVIATIONS row 8, not from any toolbox file. Breadth-first search from every source s: D(s,j) is the number
% of edges on a shortest directed path s -> j along entries W(i,j) ~= 0; D(s,s) = 0; Inf when j cannot be reached. Only integers occur.
A = full(W) ~= 0;
n = size(A, 1);
D = Inf(n);
for s = 1:n
    seen = false(1, n);
    seen(s) = true;
    front = seen;
    D(s, s) = 0;
    step = 0;
    while any(front)
        step = step + 1;
        front = any(A(front, :), 1) & ~seen;
        D(s, front) = step;
        seen = seen | front;
    end
end
end
