function varargout = community_louvain(varargin)
% G3 battery (P2-11 section 4.1; H5). Follows the spec wording only (DEVIATIONS 41; P2-06 sections 2.1 and 2.5). Same name as BCT 2019's
% community_louvain, first on the path; it keeps BCT 2019's function through the handle the driver captured before this folder was added
% (global P210O.community_louvain; driver duty, as in H4).
%   one or two arguments (W, or W and gamma):
%       W has an entry strictly below zero: call BCT's function with (W, gamma, [], 'negative_asym'), gamma as given or 1; branch signed
%       otherwise: call it with exactly the arguments received; branch pass
%   more than two arguments: call it with exactly the arguments received; branch pass3
% It returns the outputs BCT's function returns for the number of outputs asked. It touches no random stream and takes no k' place.
% It writes only the branch counters of P2-11 section 3.6 item 3: global G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0,
% 'first', ''); the driver sets it at the start of a job and reads differences around each item for the per-item triple [signed pass pass3].
global G3LV
if isempty(G3LV) || ~isstruct(G3LV)
    G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
end
fh = p210_orig('community_louvain');
args = varargin;
if nargin >= 1 && nargin <= 2
    W = varargin{1};
    if any(W(:) < 0)
        branch = 'signed';
        gamma = 1;
        if nargin == 2, gamma = varargin{2}; end
        args = {W, gamma, [], 'negative_asym'};
    else
        branch = 'pass';
    end
else
    branch = 'pass3';
end
G3LV.calls = G3LV.calls + 1;
G3LV.(branch) = G3LV.(branch) + 1;
if isempty(G3LV.first), G3LV.first = branch; end
[varargout{1:max(nargout, 1)}] = fh(args{:});
end
