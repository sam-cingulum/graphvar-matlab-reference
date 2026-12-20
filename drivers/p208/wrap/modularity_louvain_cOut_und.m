function varargout = modularity_louvain_cOut_und(varargin)
% P2-08 battery: same-name seeding wrapper (kind 'meas'): sets or logs the stream, then calls the original through its captured handle
global P208O
[varargout{1:max(nargout, 1)}] = p208_call('modularity_louvain_cOut_und', 'meas', P208O.modularity_louvain_cOut_und, nargout, varargin{:});
end
