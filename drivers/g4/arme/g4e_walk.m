function p = g4e_walk(P, i, j)
% G4 battery (P2-12 section 4), used by g4e_path_trans and g4e_search_info: the nodes of the path from i to j, both included.
% Written only from P2-03 section 3 (DEVIATIONS row 29), not from any toolbox file: follow the next-node matrix until j is reached.
n = size(P, 1);
p = i;
while p(end) ~= j
    if numel(p) > n - 1
        error('GV:measure:pathWalk', 'internal error: the shortest-path walk from node %d to node %d did not reach %d', i, j, j);
    end
    p(end + 1) = P(p(end), j); %#ok<AGROW>
end
end
