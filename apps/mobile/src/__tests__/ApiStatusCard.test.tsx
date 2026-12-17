import { describe, expect, it, jest } from '@jest/globals';
import type { Health } from '@humantwin/api-client';
import { fireEvent, render, screen } from '@testing-library/react-native';

import { ApiStatusCard } from '@/components/ApiStatusCard';

const healthy: Health = {
  status: 'ok',
  version: '0.1.0',
  services: {
    database: { status: 'up', detail: { migration: 'abc' } },
    redis: { status: 'up', detail: {} },
    storage: { status: 'up', detail: { private: true } },
    kg: {
      status: 'up',
      detail: { counts: { foods: 30020, drugs: 1507, studies: 23531, products: 73, allergen_links: 14 } },
    },
  },
};

describe('ApiStatusCard', () => {
  it('shows a loading state', async () => {
    await render(<ApiStatusCard isLoading isError={false} onRetry={() => {}} />);
    expect(screen.getByText('Checking the API…')).toBeTruthy();
  });

  it('shows "API connected" and the KG counts when every service is up', async () => {
    await render(<ApiStatusCard detailed health={healthy} isLoading={false} isError={false} onRetry={() => {}} />);
    expect(screen.getByText('API connected')).toBeTruthy();
    expect(screen.getByTestId('kg-counts').props.children.join('')).toContain('30,020 foods');
    expect(screen.getByText('Knowledge graph')).toBeTruthy();
  });

  it('says which state it is in words, not only colour, when a service is down', async () => {
    const degraded: Health = {
      ...healthy,
      status: 'degraded',
      services: { ...healthy.services, redis: { status: 'down', detail: {} } },
    };
    await render(<ApiStatusCard detailed health={degraded} isLoading={false} isError={false} onRetry={() => {}} />);
    expect(screen.getByText('API connected, some services down')).toBeTruthy();
    expect(screen.getByText('▲ down')).toBeTruthy();
  });

  it('offers a retry when the API cannot be reached', async () => {
    const onRetry = jest.fn();
    await render(<ApiStatusCard isLoading={false} isError onRetry={onRetry} />);
    expect(screen.getByText('API not reachable')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Try again' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
