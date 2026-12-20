function varargout = consensus_adapted_louvain(varargin)
% P2-08 battery: same-name seeding wrapper (kind 'meas'): sets or logs the stream, then calls the original through its captured handle
global P208O
[varargout{1:max(nargout, 1)}] = p208_call('consensus_adapted_louvain', 'meas', P208O.consensus_adapted_louvain, nargout, varargin{:});
end
