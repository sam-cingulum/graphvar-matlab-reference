function D = graphallshortestpaths(M, varargin)
% G3 battery (P2-11 section 4.2, item 1; H4). Follows the spec wording and DEVIATIONS 33 option (b) as P2-05 section 3.4 steps 1 and 2
% state it. The function does not exist on R2026b, so this same-name stand-in shadows nothing. M is a square matrix of lengths (the
% caller passes the reciprocal of W: +Inf where W is 0). Form L from M by replacing every +Inf by 0 ("no edge" in BCT's convention) and
% setting the diagonal to 0; return BCT 2019's distance_wei(L) (unreachable pairs +Inf, diagonal 0). It draws nothing and logs nothing.
% Any argument after M is refused: the stand-in is specified for the one-argument call only.
if ~isempty(varargin)
    error('g3:graphallshortestpaths:nargin', 'graphallshortestpaths stand-in takes one argument');
end
L = full(M);
L(L == Inf) = 0;
n = size(L, 1);
L(1:n + 1:end) = 0;
D = distance_wei(L);
end
