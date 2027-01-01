#
# spec file for package coinpulse
#
# Copyright (c) 2027 CoinPulse Contributors
#
# All modifications and additions to the file contributed by third parties
# remain the property of their copyright owners, unless otherwise agreed
# upon. The license for this file, and modifications and additions to the
# file, is the same license as for the pristine package itself (unless the
# license for the pristine package is not an Open Source License, in which
# case the license is the MIT License). An "Open Source License" is a
# license that conforms to the Open Source Definition (Version 1.9)
# published by the Open Source Initiative.

# Please submit bugfixes or comments via https://bugs.opensuse.org/
#

%define pythons python3

Name:           coinpulse
Version:        1.1.0
Release:        0
Summary:        Real-time Qt6 cryptocurrency price and portfolio tracker
License:        MIT
Group:          Productivity/Office/Finance
URL:            https://github.com/euphonic-euphemism/CoinPulse
Source0:        %{url}/archive/v%{version}/CoinPulse-%{version}.tar.gz
BuildRequires:  AppStream
BuildRequires:  desktop-file-utils
BuildRequires:  fdupes
BuildRequires:  hicolor-icon-theme
BuildRequires:  python-rpm-macros
BuildRequires:  python3-pip
BuildRequires:  python3-setuptools
BuildRequires:  python3-wheel
Requires:       python3-PyQt6
BuildArch:      noarch

%description
CoinPulse is a native Qt6 desktop cryptocurrency and DeFi tracker that streams
live sub-second price updates via WebSockets from Coinbase Exchange and Kraken,
supports searching and tracking virtually any coin via CoinGecko, integrates
DeFiLlama analytics (Protocols TVL, Chains, Stablecoins, and Top Yields), and
includes interactive charts, portfolio P&L tracking, and price alerts.

%prep
%autosetup -p1 -n CoinPulse-%{version}

%build
%pyproject_wheel

%install
%pyproject_install
install -Dm644 data/%{name}.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop
install -Dm644 data/%{name}.metainfo.xml %{buildroot}%{_datadir}/metainfo/%{name}.metainfo.xml
install -Dm644 data/%{name}.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%fdupes %{buildroot}%{python3_sitelib}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop
appstreamcli validate --no-net %{buildroot}%{_datadir}/metainfo/%{name}.metainfo.xml

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{python3_sitelib}/%{name}/
%{python3_sitelib}/%{name}-%{version}.dist-info/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/metainfo/%{name}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%changelog
