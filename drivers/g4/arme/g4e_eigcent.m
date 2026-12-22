function v = g4e_eigcent(W)
% G4 battery, arm E body E10 (P2-12 section 4): eigenvector centrality from the dense eig, M78 and M79, for n = 1,000. Output n x 1.
% Written only from P2-07 sections 1.2 and 1.4 and DEVIATIONS rows 45 and 46, not from any toolbox file: the first largest eigenvalue and the
% absolute values of its column of V.
[V, D] = eig(full(W));
[~, idx] = max(diag(D));
v = abs(V(:, idx));
end
